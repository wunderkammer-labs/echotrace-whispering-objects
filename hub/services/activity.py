import json
import sqlite3


def log_activity(
    db: sqlite3.Connection, wall_ms: int, kind: str, details: dict[str, object] | None = None
) -> None:
    db.execute(
        "INSERT INTO activity_log(occurred_ms,kind,details) VALUES (?,?,?)",
        (wall_ms, kind, json.dumps(details or {}, allow_nan=False, sort_keys=True)),
    )
