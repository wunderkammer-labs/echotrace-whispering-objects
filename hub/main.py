import argparse
import os
import pwd
import signal
import socket
import sqlite3
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path
from queue import Empty
from threading import Event, Thread

from hub import __version__
from hub.audit_queue import AUDIT_QUEUE, import_audit
from hub.db.store import connect, mutation, open_current
from hub.local_control import ControlSocket, read_packet, write_packet
from hub.renewal import expiry_ms
from hub.services import (
    content,
    incident_log,
    recovery_media,
    restore_queue,
    staging,
    system_clock,
    update_check,
)
from hub.services.beacon_listener import BeaconListener, take_in
from hub.services.clock_recovery import ClockRecovery
from hub.services.clock_state import os_clock_synchronised, start_clock
from hub.services.coordinator import Coordinator, Upkeep
from hub.services.diagnostics import signal_issue
from hub.services.generation import Generations
from hub.services.releases import configured_repository
from hub.services.time import HubClock, Moment
from hub.services.visits import installation
from shared.incidents import RECORDER, capture_program_errors, record
from shared.mqtt_topics import NODE_CHANNELS, fields, integer, named, topic
from shared.mqtt_transport import BrokerLink
from shared.runtime_config import broker_config, read_config

BEACON_INTAKE_MS = 1_000
RECORDS_MS = 1_000
make_listener = BeaconListener


def check_release(root: Path, wall_ms: int) -> None:
    try:
        update_check.check(root, wall_ms)
    except OSError as error:
        record("updates", "release_check", "failed", error=error)


def staff_certificate_valid(cert: dict[str, object]) -> bool:
    return (
        subprocess.run(
            [
                "openssl",
                "verify",
                "-verify_hostname",
                "echotrace.local",
                "-CAfile",
                named(cert.get("ca"), maximum=4096),
                named(cert.get("certificate"), maximum=4096),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=3,
        ).returncode
        == 0
    )


def host_operation(action: str, *, timeout: int = 5, **arguments: object) -> bool:
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(timeout)
            client.connect("/run/echotrace-host/control.sock")
            with client.makefile("rwb") as stream:
                write_packet(stream, {"action": action, **arguments})
                answer = read_packet(stream)
    except (OSError, ValueError) as error:
        record("service", "host_operation", "failed", error=error, repeats=True, action=action)
        return False
    if answer.get("ok") is not True:
        record(
            "service", "host_operation", "refused", repeats=True, action=action,
            detail=str(answer.get("error", "")),
        )
        return False
    return True


def set_host_clock(value: int) -> None:
    if not host_operation("set-time", utc_ms=value):
        raise ValueError("The hub couldn’t change its clock. Try again, or restart the hub.")


def certificate_expiry(cert: dict[str, object]) -> int | None:
    try:
        return expiry_ms(Path(named(cert.get("certificate"), maximum=4096)))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        record("service", "certificate_unreadable", "failed", error=error, repeats=True)
        return None


def upkeep_for(db: sqlite3.Connection, cfg: dict[str, object]) -> Upkeep:
    queue = Path(named(cfg.get("audit_queue", str(AUDIT_QUEUE)), maximum=4096))
    cert = fields(cfg["staff_tls"])
    assets = Path(db.execute("PRAGMA database_list").fetchone()[2]).parent / "assets"
    update_thread: Thread | None = None

    def sync_recovery(now: Moment) -> None:
        root = assets.parents[2]
        if (root / "transport" / "broker-ca.pem").is_file():
            recovery_media.sync_issues(db, root, now)

    def import_queued(now: Moment) -> None:
        nonlocal update_thread
        if queue.is_dir():
            import_audit(db, queue, now.wall_ms)
        staging.sweep_expired(db, assets, now)
        content.reclaim_revisions(db, assets)
        staging.sweep_orphans(db, assets, now)
        if configured_repository():
            root = assets.parents[2]
            saved = update_check.current(root)
            with mutation(db):
                signal_issue(
                    db, "hub/update", "hub", "software_update_available", "reminder",
                    saved.available, now,
                )
            if saved.due(now.wall_ms) and (update_thread is None or not update_thread.is_alive()):
                update_thread = Thread(
                    target=check_release, args=(root, now.wall_ms), daemon=True,
                )
                update_thread.start()

    return Upkeep(
        import_audit=import_queued,
        renew=lambda: host_operation("renew-if-due"),
        certificate_expiry=lambda: certificate_expiry(cert),
        recovery_sync=sync_recovery,
    )


def run(
    db: sqlite3.Connection, cfg: dict[str, object], stopping: Event, pending_restore: Path,
) -> None:
    open_current(db)
    incident_log.started(db, "core", RECORDER, __version__)
    try:
        coordinate(db, cfg, stopping, pending_restore)
    except BaseException as error:
        record("core", "service_failed", "failed", error=error)
        incident_log.flush(db, RECORDER, everything=True)
        raise
    incident_log.stopped(db, "core", RECORDER)


def coordinate(
    db: sqlite3.Connection, cfg: dict[str, object], stopping: Event, pending_restore: Path,
) -> None:
    clock = HubClock()

    def subscriptions() -> list[str]:
        return [
            topic(row[0], channel)
            for row in db.execute("SELECT id FROM node WHERE revoked=0 ORDER BY id")
            for channel in sorted(NODE_CHANNELS)
        ]

    link = BrokerLink("hub", broker_config(cfg["broker"]), subscriptions())
    cert = fields(cfg["staff_tls"])
    started = clock.now(False)
    with mutation(db):
        start_clock(db, started, os_clock_synchronised())
    upkeep = upkeep_for(db, cfg)
    upkeep.import_audit(started)
    coordinator = Coordinator(
        db,
        clock.boot,
        link.publish,
        not staff_certificate_valid(cert),
        started_mono_ms=started.mono_ms,
        clock_synchronised=os_clock_synchronised,
        upkeep=upkeep,
        assets=Path(db.execute("PRAGMA database_list").fetchone()[2]).parent / "assets",
    )
    connection_before = False
    next_tick = 0
    next_subscriptions = 0
    next_beacons = 0
    next_records = 0
    with ExitStack() as scope:
        listener = make_listener()
        listener.start()
        scope.callback(listener.stop)
        recovery = None
        system_time = None
        if cfg.get("recovery_socket"):
            recovery = ControlSocket(
                Path(named(cfg["recovery_socket"], maximum=4096)),
                group="echotrace-recovery",
                peer_uid=integer(cfg.get("recovery_uid")),
            )
            scope.callback(recovery.close)
        if cfg.get("web_clock"):
            system_time = ControlSocket(
                system_clock.SOCKET, group="echotrace-proxy",
                peer_uid=pwd.getpwnam("echotrace-web").pw_uid,
            )
            scope.callback(system_time.close)

        def change_clock(request: dict[str, object]) -> dict[str, object]:
            try:
                actor = named(request.get("actor"), maximum=36)
                if not db.execute(
                    "SELECT 1 FROM staff_account WHERE id=? AND role='administrator' AND active=1",
                    (actor,),
                ).fetchone():
                    raise ValueError("Only an administrator can change the clock.")
                system_clock.change(
                    db, fields(request.get("settings")), actor, clock.now(False),
                    os_clock_synchronised(), set_host_clock,
                )
                return {"ok": True}
            except ValueError as error:
                record("settings", "clock_change", "refused", error=error)
                return {"error": str(error)}

        repair = ClockRecovery(
            coordinator.exhibit,
            set_host_clock,
            lambda: host_operation("renew-certificates"),
            lambda: staff_certificate_valid(cert),
        )
        link.start()
        scope.callback(link.close)
        while not stopping.is_set() and not pending_restore.exists():
            now = clock.now(bool(installation(db)["clock_confirmed"]))
            if now.mono_ms >= next_subscriptions:
                link.replace_subscriptions(subscriptions())
                next_subscriptions = now.mono_ms + 1_000
            if recovery is not None:
                recovery.poll(
                    lambda request: repair.handle(request, clock.now(now.confirmed)),
                    challenge=lambda: repair.initiate(now),
                )
            if system_time is not None:
                system_time.poll(change_clock)
            if link.connected.is_set() != connection_before:
                coordinator.last_signature = None
                coordinator.sent_revocations.clear()
                connection_before = link.connected.is_set()
            if now.mono_ms >= next_beacons:
                next_beacons = now.mono_ms + BEACON_INTAKE_MS
                take_in(db, listener.drain(), now)
            if now.mono_ms >= next_tick:
                next_tick = now.mono_ms + 250
                try:
                    coordinator.tick(now)
                except ConnectionError as error:
                    record("messages", "send_failed", "failed", error=error, repeats=True)
                    coordinator.last_signature = None
            if now.mono_ms >= next_records:
                next_records = now.mono_ms + RECORDS_MS
                incident_log.flush(db, RECORDER)
            try:
                path, data, retained = link.incoming.get(timeout=0.10)
            except Empty:
                continue
            received = clock.now(bool(installation(db)["clock_confirmed"]))
            coordinator.take(path, data, received, retained)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    capture_program_errors("core")
    cfg = read_config(args.config)
    stop = Event()
    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, lambda _signum, _frame: stop.set())
    generations = Generations(Path(named(cfg["state_root"], maximum=4096)))
    launch = "/usr/lib/echotrace/launch"
    with generations.maintenance():
        selected = generations.path(generations.recover()) / "runtime"
    if (
        selected.is_dir() and Path(launch).exists()
        and Path(sys.prefix).resolve() != selected.resolve()
    ):
        os.execv(launch, [launch, "core"])
    pending_restore = restore_queue.pending(generations.root)
    while not stop.is_set():
        if pending_restore.exists():
            try:
                restart = restore_queue.process(
                    generations.root, HubClock().now(False),
                    lambda: host_operation("restart-web", timeout=20),
                )
                incident_log.save(generations.root, RECORDER)
                if restart:
                    os.execv(launch, [launch, "core"])
            except BlockingIOError:
                stop.wait(0.25)
            continue
        with generations.maintenance(shared=True):
            db = connect(generations.path(generations.selected()) / "hub.db")
            try:
                run(db, cfg, stop, pending_restore)
            finally:
                db.close()


if __name__ == "__main__":
    main()
