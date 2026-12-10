from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from sqlite3 import Connection
from tempfile import TemporaryDirectory
from time import monotonic, sleep

from hub.local_control import ControlSocket
from hub.recovery_cli import relay
from hub.services.clock_recovery import ClockRecovery
from hub.services.exhibit import Exhibit
from hub.services.time import Moment


def test_offline_clock_recovery_uses_the_local_one_request_channel(gallery: Connection) -> None:
    now = Moment(1_780_000_000_000, 1200, "recovery", False)
    exhibit = Exhibit(gallery, clock_recovery=True)
    applied: list[int] = []
    repair = ClockRecovery(exhibit, applied.append, lambda: True, lambda: bool(applied))
    with TemporaryDirectory(prefix="et-control-", dir="/tmp") as directory:
        path = Path(directory) / "recovery.sock"
        endpoint = ControlSocket(path)
        assert path.stat().st_mode & 0o007 == 0
        try:
            with ThreadPoolExecutor() as workers:
                reply = workers.submit(relay, path, {"action": "set_time", "utc_ms": now.wall_ms})
                deadline = monotonic() + 3
                while not reply.done() and monotonic() < deadline:
                    endpoint.poll(
                        lambda request: repair.handle(request, now),
                        challenge=lambda: repair.initiate(now),
                    )
                    sleep(0.001)
                assert reply.result(timeout=5) == {"verified": True}
        finally:
            endpoint.close()
    assert applied == [now.wall_ms]
    assert not exhibit.clock_recovery
