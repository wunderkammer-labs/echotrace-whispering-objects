import argparse
import grp
import logging
import os
import pwd
import signal
import sqlite3
import subprocess
import time
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from secrets import token_hex
from threading import Event

from hub.audit_queue import AUDIT_QUEUE, clock_recovered_this_boot, queue_audit
from hub.db.store import connect
from hub.local_control import ControlSocket
from hub.object_authority import approve_next, refresh_permissions
from hub.renewal import reload_transport, renew_if_due, rotate_leaves
from hub.services import host_files, restore_queue
from hub.services.clock_recovery import CLOCK_REQUEST_MS
from hub.services.generation import Generations
from hub.services.software_update import ARCHIVE
from hub.services.visits import installation
from hub.trust import Certificate
from shared.mqtt_topics import integer
from shared.recover import MAX_UTC_MS, MIN_UTC_MS

ROOT = Path("/var/lib/echotrace")
LOG = logging.getLogger(__name__)
FALLBACK_INTERVAL_MS = 2_000
HOST_FILES_INTERVAL_S = 30
HOST_FILES_RETRY_S = 600


def current_state() -> dict[str, int]:
    store = Generations(ROOT)
    with closing(connect(store.path(store.selected()) / "hub.db", readonly=True)) as db:
        state = installation(db)
        return {"clock_confirmed": int(state["clock_confirmed"]), "is_open": int(state["is_open"])}


def authorities() -> tuple[Certificate, Certificate]:
    identity = ROOT / "identity"
    return (
        Certificate(identity / "staff/issuer.pem", identity / "staff/issuer.key"),
        Certificate(identity / "broker/issuer.pem", identity / "broker/issuer.key"),
    )


def set_system_time(value: int) -> None:
    subprocess.run(
        ["/bin/date", "-u", "--set", f"@{value // 1000}.{value % 1000:03}"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        check=True,
        timeout=3,
    )


def staff_certificate_valid() -> bool:
    staff, _ = authorities()
    result = subprocess.run(
        [
            "openssl",
            "verify",
            "-verify_hostname",
            "echotrace.local",
            "-CAfile",
            str(staff.certificate),
            str(ROOT / "transport/current/staff/leaf.pem"),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
        timeout=3,
    )
    return result.returncode == 0


def clock_trusted() -> bool:
    return bool(current_state()["clock_confirmed"]) or clock_recovered_this_boot(AUDIT_QUEUE)


def action(request: dict[str, object]) -> dict[str, object]:
    try:
        if request.get("action") == "set-time" and set(request) == {"action", "utc_ms"}:
            set_system_time(integer(request.get("utc_ms"), minimum=MIN_UTC_MS, maximum=MAX_UTC_MS))
        elif request == {"action": "renew-certificates"}:
            if not clock_trusted():
                raise ValueError("Confirm the clock before renewing certificates")
            rotate_leaves(
                ROOT / "transport", *authorities(), reload_transport, broker_group="mosquitto"
            )
        elif request == {"action": "renew-if-due"}:
            renewed = renew_if_due(
                ROOT / "transport",
                *authorities(),
                reload_transport,
                int(time.time() * 1000),
                bool(current_state()["clock_confirmed"]),
                broker_group="mosquitto",
            )
            return {"ok": True, "renewed": renewed}
        elif request == {"action": "restart-web"}:
            active = restore_queue.active(ROOT)
            if not active or restore_queue.reason(ROOT, active) != "update":
                raise ValueError("No software switch is in progress")
            subprocess.run(
                ["systemctl", "restart", "echotrace-web.service"], capture_output=True,
                check=True, timeout=15,
            )
            subprocess.run(
                ["systemctl", "is-active", "--quiet", "echotrace-web.service"],
                capture_output=True, check=True, timeout=3,
            )
        else:
            raise ValueError("Unsupported host recovery operation")
    except subprocess.SubprocessError as exc:
        raise ValueError("Host recovery operation failed") from exc
    return {"ok": True}


class Fallback:
    def __init__(
        self,
        perform: Callable[[dict[str, object]], dict[str, object]],
        may_set_time: Callable[[], bool],
        record: Callable[[int, str, dict[str, object]], str],
        wall_ms: Callable[[], int],
        monotonic_ms: Callable[[], int],
    ) -> None:
        self.perform = perform
        self.may_set_time = may_set_time
        self.record = record
        self.wall_ms = wall_ms
        self.monotonic_ms = monotonic_ms
        self.challenge: str | None = None
        self.deadline_ms = 0
        self.next_allowed_ms = 0

    def initiate(self) -> dict[str, object]:
        self.challenge = token_hex(24)
        self.deadline_ms = self.monotonic_ms() + CLOCK_REQUEST_MS
        return {"nonce": self.challenge, "expires_in_ms": CLOCK_REQUEST_MS}

    def handle(self, request: dict[str, object]) -> dict[str, object]:
        nonce, self.challenge = self.challenge, None
        now = self.monotonic_ms()
        if nonce is None or request.get("nonce") != nonce or now >= self.deadline_ms:
            raise ValueError("Recovery request expired or already used")
        if now < self.next_allowed_ms:
            raise ValueError("Wait before trying again")
        self.next_allowed_ms = now + FALLBACK_INTERVAL_MS
        if request.get("action") == "set_time" and set(request) == {"nonce", "action", "utc_ms"}:
            if not self.may_set_time():
                raise ValueError("Close the exhibit before setting the time")
            value = integer(request.get("utc_ms"), minimum=MIN_UTC_MS, maximum=MAX_UTC_MS)
            before = self.wall_ms()
            self.perform({"action": "set-time", "utc_ms": value})
            self.record(value, "clock_recovered", {"from_ms": before, "to_ms": value})
            return {"verified": False, "queued": True}
        if request.get("action") == "renew_certificates" and set(request) == {"nonce", "action"}:
            self.perform({"action": "renew-certificates"})
            self.record(self.wall_ms(), "certificates_repaired", {})
            return {"verified": True, "queued": True}
        raise ValueError("Unsupported recovery action")


def refresh_host_files() -> bool:
    if restore_queue.active(ROOT):
        return False
    store = Generations(ROOT)
    archive = store.path(store.selected()) / ARCHIVE
    if not archive.is_file() or not host_files.due(archive):
        return False
    subprocess.run(
        ["systemctl", "start", "--no-block", host_files.HUB_SERVICE], capture_output=True,
        check=True, timeout=15,
    )
    return True


def audit_directory(group: str) -> Path:
    AUDIT_QUEUE.mkdir(mode=0o770, exist_ok=True)
    os.chown(AUDIT_QUEUE, 0, grp.getgrnam(group).gr_gid)
    AUDIT_QUEUE.chmod(0o770)
    return AUDIT_QUEUE


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--socket", type=Path, required=True)
    parser.add_argument("--fallback-socket", type=Path, required=True)
    args = parser.parse_args()
    queue = audit_directory("echotrace-core")
    listener = ControlSocket(
        args.socket,
        group="echotrace-core",
        peer_uid=pwd.getpwnam("echotrace-core").pw_uid,
    )
    fallback_listener = ControlSocket(
        args.fallback_socket,
        group="echotrace-recovery",
        peer_uid=pwd.getpwnam("echotrace-recovery").pw_uid,
    )
    fallback = Fallback(
        action,
        lambda: not current_state()["is_open"] or not staff_certificate_valid(),
        lambda wall, kind, details: queue_audit(queue, wall, kind, details),
        lambda: int(time.time() * 1000),
        lambda: time.monotonic_ns() // 1_000_000,
    )
    stop = Event()
    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, lambda _signum, _frame: stop.set())
    try:
        next_join = 0.0
        next_refresh = 0.0
        permissions_current = False
        while not stop.wait(0.025):
            listener.poll(action)
            fallback_listener.poll(fallback.handle, challenge=fallback.initiate)
            now = time.monotonic()
            if now >= next_join:
                next_join = now + 5
                try:
                    if not permissions_current:
                        refresh_permissions(ROOT)
                        permissions_current = True
                    approve_next(ROOT)
                except (OSError, ValueError, sqlite3.Error, subprocess.SubprocessError):
                    LOG.warning(
                        "Could not prepare an approved object’s credential.", exc_info=True,
                    )
            if now >= next_refresh:
                next_refresh = now + HOST_FILES_INTERVAL_S
                try:
                    if refresh_host_files():
                        next_refresh = now + HOST_FILES_RETRY_S
                except (OSError, ValueError, subprocess.SubprocessError):
                    next_refresh = now + HOST_FILES_RETRY_S
                    LOG.warning(
                        "Could not start installing the update’s setup files.", exc_info=True,
                    )
    finally:
        listener.close()
        fallback_listener.close()


if __name__ == "__main__":
    main()
