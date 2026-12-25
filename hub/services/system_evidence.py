import base64
import sqlite3
import zlib
from collections.abc import Iterator

from hub.db.store import mutation
from hub.services.record_period import period
from hub.services.time import DAY_MS, Moment
from shared.incidents import Recorder, shortened
from shared.mqtt_topics import fields, identifier, integer, named

KEEP_MS = 7 * DAY_MS
LIMIT_BYTES = 64 * 1024 * 1024
ROWS_LIMIT = 200
PARTS_LIMIT = 200
CONTENT_LIMIT = 256 * 1024
SIZE = "160+length(cast(message AS BLOB))"


def _text(value: object, limit: int = 300) -> str:
    if not isinstance(value, str):
        raise ValueError("Expected text")
    return value[:limit]


def _rows(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list) or not 1 <= len(value) <= ROWS_LIMIT:
        raise ValueError("Expected a list of entries")
    return [fields(row) for row in value]


def receive_journal(
    db: sqlite3.Connection, node: str, value: object, now: Moment,
) -> None:
    entries = []
    for row in _rows(value):
        age = row.get("age_ms")
        occurred = integer(row.get("wall_ms")) if age is None else now.wall_ms - integer(age)
        entries.append((
            node, _text(row.get("cursor")), _text(row.get("boot")), occurred, now.wall_ms,
            int(age is not None and now.confirmed), integer(row.get("priority"), maximum=7),
            _text(row.get("unit")), _text(row.get("identifier")), _text(row.get("pid")),
            shortened(_text(row.get("message"), CONTENT_LIMIT)),
        ))
    with mutation(db):
        db.executemany(
            "INSERT OR IGNORE INTO system_log(node_id,cursor,boot,occurred_ms,received_ms,"
            "time_certain,priority,unit,identifier,pid,message) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            entries,
        )


def _unpacked(value: object) -> str:
    try:
        reader = zlib.decompressobj()
        content = reader.decompress(base64.b64decode(_text(value, CONTENT_LIMIT)), CONTENT_LIMIT)
    except (ValueError, zlib.error) as error:
        raise ValueError("Unreadable device snapshot") from error
    if reader.unconsumed_tail:
        raise ValueError("The device snapshot is too large")
    if not reader.eof:
        raise ValueError("The device snapshot is incomplete")
    return content.decode("utf-8", "replace")


def receive_snapshot(
    db: sqlite3.Connection, node: str, value: object, now: Moment,
) -> None:
    pieces = []
    for row in _rows(value):
        parts = integer(row.get("parts"), minimum=1, maximum=PARTS_LIMIT)
        pieces.append((
            node, named(row.get("name")), integer(row.get("part"), maximum=parts - 1), parts,
            integer(row.get("collected_ms")), now.wall_ms, _unpacked(row.get("content")),
        ))
    with mutation(db):
        for piece in pieces:
            db.execute("INSERT OR REPLACE INTO device_snapshot VALUES (?,?,?,?,?,?,?)", piece)
            db.execute(
                "DELETE FROM device_snapshot WHERE node_id=? AND name=? AND part>=?",
                (node, piece[1], piece[3]),
            )


def receive(
    db: sqlite3.Connection, node: str, body: dict[str, object], now: Moment,
) -> bool:
    if not {"journal", "snapshot"} & body.keys():
        return False
    identifier(body.get("batch"))
    if "journal" in body:
        receive_journal(db, node, body["journal"], now)
    else:
        receive_snapshot(db, node, body["snapshot"], now)
    return True


def rotate(
    db: sqlite3.Connection, now: Moment, log: Recorder, limit_bytes: int = LIMIT_BYTES,
) -> None:
    with mutation(db):
        oldest = period(db, now.wall_ms, KEEP_MS).start_ms
        db.execute("DELETE FROM system_log WHERE received_ms<?", (oldest,))
        size = db.execute(f"SELECT coalesce(sum({SIZE}),0) FROM system_log").fetchone()[0]
        if size <= limit_bytes:
            return
        chosen = (
            f"SELECT id FROM (SELECT id,sum({SIZE}) OVER (ORDER BY id DESC) AS kept"
            " FROM system_log) WHERE kept>?"
        )
        target = (limit_bytes * 9 // 10,)
        count, first, last = db.execute(
            "SELECT count(*),min(occurred_ms),max(occurred_ms) FROM system_log"
            f" WHERE id IN ({chosen})", target,
        ).fetchone()
        db.execute(f"DELETE FROM system_log WHERE id IN ({chosen})", target)
    log.record(
        "diagnostics", "evidence_lost", "lost", reason="log_full", count=count,
        first_wall_ms=first, last_wall_ms=last, kind="journal",
    )


def sections(db: sqlite3.Connection, node: str) -> Iterator[tuple[str, int, str, bool]]:
    names = db.execute(
        "SELECT DISTINCT name FROM device_snapshot WHERE node_id=? ORDER BY name", (node,)
    ).fetchall()
    for (name,) in names:
        rows = db.execute(
            "SELECT parts,collected_ms,content FROM device_snapshot"
            " WHERE node_id=? AND name=? ORDER BY part", (node, name),
        ).fetchall()
        whole = len(rows) == rows[-1]["parts"] and len({row["collected_ms"] for row in rows}) == 1
        yield name, max(row["collected_ms"] for row in rows), "".join(
            row["content"] for row in rows
        ), whole
