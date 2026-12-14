import sqlite3
from uuid import uuid4

from hub.db.store import mutation
from hub.services.time import Moment

ATTEMPT_MS = 60_000


def begin(db: sqlite3.Connection, beacon: str | None, now: Moment) -> str:
    attempt_id = str(uuid4())
    with mutation(db):
        expire(db, now)
        db.execute(
            "INSERT INTO pairing_attempt (id, beacon_id, requested_wall_ms, expires_wall_ms)"
            " VALUES (?,?,?,?)",
            (attempt_id, beacon, now.wall_ms, now.wall_ms + ATTEMPT_MS),
        )
        pending = db.execute(
            "SELECT tag FROM pending_tag ORDER BY read_wall_ms DESC LIMIT 1"
        ).fetchone()
        if pending is not None:
            db.execute(
                "UPDATE pairing_attempt SET tag=? WHERE id=?", (pending["tag"], attempt_id)
            )
            db.execute("DELETE FROM pending_tag WHERE tag=?", (pending["tag"],))
    return attempt_id


def receive(db: sqlite3.Connection, attempt_id: str | None, tag: str, now: Moment) -> None:
    with mutation(db):
        attempt = (
            db.execute(
                "SELECT id FROM pairing_attempt"
                " WHERE id=? AND expires_wall_ms>? AND tag IS NULL",
                (attempt_id, now.wall_ms),
            ).fetchone()
            if attempt_id
            else None
        )
        if attempt is not None:
            db.execute("UPDATE pairing_attempt SET tag=? WHERE id=?", (tag, attempt["id"]))
            return
        db.execute(
            "INSERT INTO pending_tag (tag, read_wall_ms) VALUES (?,?)"
            " ON CONFLICT(tag) DO UPDATE SET read_wall_ms=excluded.read_wall_ms",
            (tag, now.wall_ms),
        )


def tag_for(db: sqlite3.Connection, attempt_id: str) -> str | None:
    row = db.execute("SELECT tag FROM pairing_attempt WHERE id=?", (attempt_id,)).fetchone()
    return None if row is None else row["tag"]


def expire(db: sqlite3.Connection, now: Moment) -> None:
    db.execute("DELETE FROM pairing_attempt WHERE expires_wall_ms<=?", (now.wall_ms,))
    db.execute("DELETE FROM pending_tag WHERE read_wall_ms<=?", (now.wall_ms - ATTEMPT_MS,))
