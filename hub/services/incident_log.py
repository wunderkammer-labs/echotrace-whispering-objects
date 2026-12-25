import json
import sqlite3
from collections.abc import Iterable
from contextlib import closing
from dataclasses import dataclass
from dataclasses import fields as dataclass_fields
from pathlib import Path

from hub.db.store import connect, mutation
from hub.services.generation import Generations
from hub.services.record_period import period
from hub.services.time import DAY_MS, Moment
from shared.incidents import LEVELS, WARNING, Recorder, record, shortened
from shared.mqtt_topics import fields, identifier, integer

KEEP_MS = 7 * DAY_MS
LIMIT_BYTES = 64 * 1024 * 1024
BATCH_LIMIT = 200
NAME_LIMIT = 200
SIZE = "120+length(cast(context AS BLOB))+length(cast(detail AS BLOB))"


@dataclass(frozen=True)
class Entry:
    source: str
    boot: str
    seq: int
    occurred_ms: int
    last_ms: int
    received_ms: int
    time_certain: int
    level: str
    component: str
    event: str
    outcome: str
    reason: str
    attempt: str
    count: int
    context: str
    detail: str


COLUMNS = ",".join(column.name for column in dataclass_fields(Entry))
INSERT = (
    f"INSERT OR IGNORE INTO diagnostic_record({COLUMNS})"
    f" VALUES ({','.join('?' * len(dataclass_fields(Entry)))})"
)


def _store(db: sqlite3.Connection, entries: Iterable[Entry]) -> int:
    before = db.total_changes
    db.executemany(INSERT, [tuple(vars(entry).values()) for entry in entries])
    return db.total_changes - before


def carry(previous: Path, restored: sqlite3.Connection) -> None:
    try:
        with closing(connect(previous, readonly=True)) as source:
            with mutation(restored):
                for table in ("diagnostic_record", "system_log", "device_snapshot"):
                    columns = ",".join(
                        row["name"] for row in source.execute(f"PRAGMA table_info({table})")
                        if row["name"] != "id"
                    )
                    places = ",".join("?" * (columns.count(",") + 1))
                    rows = source.execute(f"SELECT {columns} FROM {table} ORDER BY rowid")
                    restored.executemany(
                        f"INSERT OR IGNORE INTO {table}({columns}) VALUES ({places})",
                        (tuple(row) for row in rows),
                    )
    except (sqlite3.Error, OSError) as error:
        record("diagnostics", "records_not_carried", "lost", error=error)


def save(root: Path, log: Recorder) -> bool:
    store = Generations(root)
    try:
        with (
            store.maintenance(shared=True),
            closing(connect(store.path(store.selected()) / "hub.db")) as db,
        ):
            return flush(db, log)
    except (OSError, ValueError, sqlite3.Error):
        return False


def _text(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("Expected text")
    return value[:NAME_LIMIT]


def _entry(node: str, value: object, now: Moment) -> Entry:
    row = fields(value)
    wall = integer(row.get("wall_ms"))
    span = max(0, integer(row.get("last_wall_ms")) - wall)
    age = row.get("age_ms")
    occurred = wall if age is None else now.wall_ms - integer(age)
    if row.get("level") not in LEVELS or not isinstance(detail := row.get("detail"), str):
        raise ValueError("Unexpected record")
    return Entry(
        node, identifier(row.get("boot")), integer(row.get("seq"), minimum=1),
        occurred, occurred + span, now.wall_ms,
        int(age is not None and now.confirmed), str(row["level"]),
        _text(row.get("component")), _text(row.get("event")), _text(row.get("outcome")),
        _text(row.get("reason")), _text(row.get("attempt")),
        integer(row.get("count"), minimum=1),
        json.dumps(fields(row.get("context")), sort_keys=True), shortened(detail),
    )


def _unreadable(node: str, batch: str, place: int, error: Exception, now: Moment) -> Entry:
    return Entry(
        node, batch, place, now.wall_ms, now.wall_ms, now.wall_ms, int(now.confirmed), WARNING,
        "diagnostics", "record_unreadable", "lost", type(error).__name__, "", 1, "{}", str(error),
    )


def receive(
    db: sqlite3.Connection, node: str, body: dict[str, object], now: Moment,
) -> int:
    batch = identifier(body.get("batch"))
    rows = body.get("records")
    if not isinstance(rows, list) or not 1 <= len(rows) <= BATCH_LIMIT:
        raise ValueError("Expected a list of records")
    entries = []
    for place, row in enumerate(rows, start=1):
        try:
            entries.append(_entry(node, row, now))
        except ValueError as error:
            entries.append(_unreadable(node, batch, place, error, now))
    with mutation(db):
        return _store(db, entries)


def flush(db: sqlite3.Connection, log: Recorder, everything: bool = False) -> bool:
    records = log.take(everything)
    if not records:
        return True
    try:
        with mutation(db):
            confirmed = int(db.execute("SELECT clock_confirmed FROM installation").fetchone()[0])
            _store(db, [
                Entry(
                    "hub", row.boot, row.seq, row.wall_ms, row.last_wall_ms, row.wall_ms,
                    confirmed, row.level, row.component, row.event, row.outcome, row.reason,
                    row.attempt, row.count, json.dumps(row.context, sort_keys=True), row.detail,
                )
                for row in records
            ])
    except (sqlite3.Error, OSError) as error:
        log.give_back(records)
        log.record("diagnostics", "save_failed", "failed", error=error, repeats=True)
        return False
    return True


def rotate(
    db: sqlite3.Connection, now: Moment, log: Recorder, limit_bytes: int = LIMIT_BYTES,
) -> None:
    with mutation(db):
        oldest = period(db, now.wall_ms, KEEP_MS).start_ms
        db.execute("DELETE FROM diagnostic_record WHERE received_ms<?", (oldest,))
        size = db.execute(f"SELECT coalesce(sum({SIZE}),0) FROM diagnostic_record").fetchone()[0]
        if size <= limit_bytes:
            return
        chosen = (
            f"SELECT id FROM (SELECT id,sum({SIZE}) OVER (ORDER BY id DESC) AS kept"
            " FROM diagnostic_record) WHERE kept>?"
        )
        target = (limit_bytes * 9 // 10,)
        count, first, last = db.execute(
            "SELECT coalesce(sum(count),0),min(occurred_ms),max(last_ms) FROM diagnostic_record"
            f" WHERE id IN ({chosen})", target,
        ).fetchone()
        db.execute(f"DELETE FROM diagnostic_record WHERE id IN ({chosen})", target)
    log.record(
        "diagnostics", "records_lost", "lost", reason="log_full", count=count,
        first_wall_ms=first, last_wall_ms=last,
    )


def started(db: sqlite3.Connection, component: str, log: Recorder, release: str) -> None:
    previous = db.execute(
        "SELECT boot,started_ms,stopped FROM diagnostic_session WHERE component=?", (component,)
    ).fetchone()
    if previous is not None and not previous["stopped"]:
        log.record(
            component, "unexpected_stop", "unknown", boot=previous["boot"],
            started_wall_ms=previous["started_ms"],
        )
    with mutation(db):
        db.execute(
            "INSERT INTO diagnostic_session VALUES (?,?,?,0) ON CONFLICT(component) DO UPDATE SET"
            " boot=excluded.boot,started_ms=excluded.started_ms,stopped=0",
            (component, log.boot, log.wall()),
        )
    log.record(component, "service_started", "ok", release=release)


def stopped(db: sqlite3.Connection, component: str, log: Recorder) -> None:
    log.record(component, "service_stopped", "ok")
    if flush(db, log, everything=True):
        with mutation(db):
            db.execute(
                "UPDATE diagnostic_session SET stopped=1 WHERE component=? AND boot=?",
                (component, log.boot),
            )
