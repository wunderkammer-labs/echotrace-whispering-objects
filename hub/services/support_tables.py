import sqlite3
from collections.abc import Iterator

from hub.services.support_secrets import COLUMNS, REMOVED

JOURNEYS = (
    "SELECT id FROM journey WHERE result='in_progress' OR max(checkout_ms,"
    "coalesce(first_whisper_ms,0),coalesce(conclusion_ms,0),coalesce(observed_end_ms,0),"
    "coalesce(administrative_end_ms,0))>=:start"
    " OR id IN (SELECT journey_id FROM active_visit)"
    " OR id IN (SELECT journey_id FROM report_event WHERE max(occurred_ms,received_ms)>=:start)"
)
PLAYBACKS = "SELECT id FROM playback_fact WHERE ended_ms IS NULL OR ended_ms>=:start"
PLACEMENTS = "SELECT id FROM placement_fact WHERE removed_ms IS NULL OR removed_ms>=:start"
DATED = {
    "activity_log": "occurred_ms>=:start",
    "device_log": "occurred_ms>=:start",
    "diagnostic_record": "max(occurred_ms,last_ms,received_ms)>=:start",
    "system_log": "max(occurred_ms,received_ms)>=:start",
    "report_event": "max(occurred_ms,received_ms)>=:start",
    "journey": f"id IN ({JOURNEYS})",
    "journey_object": f"journey_id IN ({JOURNEYS})",
    "journey_step": f"journey_id IN ({JOURNEYS})",
    "playback_fact": f"id IN ({PLAYBACKS})",
    "playback_listener": f"playback_id IN ({PLAYBACKS})",
    "placement_fact": f"id IN ({PLACEMENTS})",
    "placement_missing": f"placement_id IN ({PLACEMENTS})",
    "issue_fact": "resolved_ms IS NULL OR resolved_ms>=:start",
    "exhibit_session": "closed_ms IS NULL OR closed_ms>=:start",
    "daily_total": "day>=date(:start/1000,'unixepoch','-1 day')",
}


def names(db: sqlite3.Connection) -> list[str]:
    return [str(row[0]) for row in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    )]


def columns(db: sqlite3.Connection, table: str) -> list[str]:
    return [str(row["name"]) for row in db.execute(f'PRAGMA table_info("{table}")')]


def rows(db: sqlite3.Connection, table: str, start_ms: int) -> Iterator[list[object]]:
    where = f" WHERE {DATED[table]}" if table in DATED else ""
    found = db.execute(
        f'SELECT * FROM "{table}"{where}', {"start": start_ms} if where else {},
    )
    secret = {at for at, name in enumerate(columns(db, table)) if name in COLUMNS.get(table, ())}
    for row in found:
        yield [
            REMOVED if at in secret and value is not None
            else value.hex() if isinstance(value, bytes) else value
            for at, value in enumerate(row)
        ]
