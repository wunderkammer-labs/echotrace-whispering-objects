import json
import shutil
import sqlite3
from pathlib import Path

from hub.db.store import mutation
from hub.services.time import Moment
from shared.incidents import record

LEVELS = ("Information", "Warning", "Error")
MIN_FREE_BYTES = 1_000_000


def can_write(db: sqlite3.Connection) -> bool:
    path = db.execute("PRAGMA database_list").fetchone()[2]
    if not path or path == ":memory:":
        return True
    try:
        return shutil.disk_usage(Path(path).parent).free >= MIN_FREE_BYTES
    except OSError:
        return False


def write(
    db: sqlite3.Connection,
    source: str,
    level: str,
    event: str,
    detail: str,
    now: Moment,
    *,
    node_id: str | None = None,
) -> None:
    if level not in LEVELS:
        raise ValueError("Invalid device-log level")
    source = source.strip()
    event = event.strip()
    if not source or len(source) > 120 or not event or len(event) > 80:
        raise ValueError("Invalid device-log entry")
    payload = json.dumps(
        {"source": source, "level": level, "detail": detail[:1000]},
        sort_keys=True,
        allow_nan=False,
    )
    if not can_write(db):
        record(
            "diagnostics", "device_log_not_saved", "lost", reason="disk_full", repeats=True,
            entry=event,
        )
        return
    with mutation(db):
        db.execute(
            "INSERT INTO device_log(node_id,occurred_ms,kind,details) VALUES (?,?,?,?)",
            (node_id, now.wall_ms, event, payload),
        )
