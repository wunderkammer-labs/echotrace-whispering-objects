import sqlite3
import subprocess
from collections.abc import Callable
from pathlib import Path

from hub.services.time import Moment
from hub.services.visits import installation

Runner = Callable[..., "subprocess.CompletedProcess[str]"]
BOOT_ID = Path("/proc/sys/kernel/random/boot_id")


def os_boot_id(source: Path = BOOT_ID) -> str | None:
    try:
        return source.read_text(encoding="ascii").strip() or None
    except OSError:
        return None


def os_clock_synchronised(run: Runner = subprocess.run) -> bool:
    try:
        result = run(
            ["timedatectl", "show", "--property=NTPSynchronized", "--value"],
            capture_output=True,
            text=True,
            check=False,
            timeout=2,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0 and result.stdout.strip() == "yes"


def mark_confirmed(db: sqlite3.Connection, wall_ms: int, os_boot: str | None = None) -> None:
    db.execute(
        "UPDATE installation SET clock_confirmed=1,confirmed_os_boot=?,"
        "last_confirmed_ms=max(coalesce(last_confirmed_ms,0),?) WHERE id=1",
        (os_boot or os_boot_id(), wall_ms),
    )


def start_clock(
    db: sqlite3.Connection, now: Moment, synchronised: bool, os_boot: str | None = None
) -> None:
    os_boot = os_boot or os_boot_id()
    state = installation(db)
    same_os_boot = os_boot is not None and state["confirmed_os_boot"] == os_boot
    still_valid = same_os_boot and now.wall_ms >= int(state["last_confirmed_ms"] or 0)
    if synchronised or (state["clock_confirmed"] and still_valid):
        mark_confirmed(db, now.wall_ms, os_boot)
    else:
        db.execute("UPDATE installation SET clock_confirmed=0 WHERE id=1")


def refresh_clock(
    db: sqlite3.Connection, now: Moment, synchronised: bool, os_boot: str | None = None
) -> None:
    if installation(db)["clock_confirmed"] or synchronised:
        mark_confirmed(db, now.wall_ms, os_boot)


def reference_ms(db: sqlite3.Connection, now: Moment) -> int:
    state = installation(db)
    if state["clock_confirmed"]:
        return now.wall_ms
    return int(state["last_confirmed_ms"] or 0)
