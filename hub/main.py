import argparse
import logging
import signal
import socket
import sqlite3
import subprocess
from contextlib import ExitStack
from pathlib import Path
from queue import Empty
from threading import Event

from hub.audit_queue import AUDIT_QUEUE, import_audit
from hub.db.store import connect, mutation, open_current
from hub.local_control import ControlSocket, read_packet, write_packet
from hub.renewal import expiry_ms
from hub.services.clock_recovery import ClockRecovery
from hub.services.clock_state import os_clock_synchronised, start_clock
from hub.services.coordinator import Coordinator, Upkeep
from hub.services.generation import Generations
from hub.services.time import HubClock, Moment
from hub.services.visits import installation
from shared.mqtt_topics import NODE_CHANNELS, fields, integer, named, topic
from shared.mqtt_transport import BrokerLink
from shared.runtime_config import broker_config, read_config

LOG = logging.getLogger("echotrace.core")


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


def host_operation(action: str, **arguments: object) -> bool:
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(5)
            client.connect("/run/echotrace-host/control.sock")
            with client.makefile("rwb") as stream:
                write_packet(stream, {"action": action, **arguments})
                return read_packet(stream).get("ok") is True
    except (OSError, ValueError):
        return False


def set_host_clock(value: int) -> None:
    if not host_operation("set-time", utc_ms=value):
        raise ValueError("The host clock could not be changed")


def certificate_expiry(cert: dict[str, object]) -> int | None:
    try:
        return expiry_ms(Path(named(cert.get("certificate"), maximum=4096)))
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def upkeep_for(db: sqlite3.Connection, cfg: dict[str, object]) -> Upkeep:
    queue = Path(named(cfg.get("audit_queue", str(AUDIT_QUEUE)), maximum=4096))
    cert = fields(cfg["staff_tls"])

    def import_queued(now: Moment) -> None:
        if queue.is_dir():
            import_audit(db, queue, now.wall_ms)

    return Upkeep(
        import_audit=import_queued,
        renew=lambda: host_operation("renew-if-due"),
        certificate_expiry=lambda: certificate_expiry(cert),
    )


def run(db: sqlite3.Connection, cfg: dict[str, object], stopping: Event) -> None:
    open_current(db)
    clock = HubClock()
    subscriptions = [
        topic(row[0], channel)
        for row in db.execute("SELECT id FROM node WHERE revoked=0")
        for channel in NODE_CHANNELS
    ]
    link = BrokerLink("hub", broker_config(cfg["broker"]), subscriptions)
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
    )
    connection_before = False
    next_tick = 0
    with ExitStack() as scope:
        recovery = None
        if cfg.get("recovery_socket"):
            recovery = ControlSocket(
                Path(named(cfg["recovery_socket"], maximum=4096)),
                group="echotrace-recovery",
                peer_uid=integer(cfg.get("recovery_uid")),
            )
            scope.callback(recovery.close)
        repair = ClockRecovery(
            coordinator.exhibit,
            set_host_clock,
            lambda: host_operation("renew-certificates"),
            lambda: staff_certificate_valid(cert),
        )
        link.start()
        scope.callback(link.close)
        while not stopping.is_set():
            now = clock.now(bool(installation(db)["clock_confirmed"]))
            if recovery is not None:
                recovery.poll(
                    lambda request: repair.handle(request, clock.now(now.confirmed)),
                    challenge=lambda: repair.initiate(now),
                )
            if link.connected.is_set() != connection_before:
                coordinator.last_signature = None
                coordinator.sent_revocations.clear()
                connection_before = link.connected.is_set()
            if now.mono_ms >= next_tick:
                next_tick = now.mono_ms + 250
                try:
                    coordinator.tick(now)
                except ConnectionError:
                    coordinator.last_signature = None
            try:
                path, data, retained = link.incoming.get(timeout=0.10)
            except Empty:
                continue
            received = clock.now(bool(installation(db)["clock_confirmed"]))
            try:
                coordinator.receive(path, data, received, retained)
            except (ValueError, ConnectionError):
                LOG.debug("Ignored invalid or unavailable node message")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    cfg = read_config(args.config)
    stop = Event()
    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, lambda _signum, _frame: stop.set())
    generations = Generations(Path(named(cfg["state_root"], maximum=4096)))
    with generations.maintenance():
        generations.recover()
    with generations.maintenance(shared=True):
        db = connect(generations.path(generations.selected()) / "hub.db")
        try:
            run(db, cfg, stop)
        finally:
            db.close()


if __name__ == "__main__":
    main()
