import sqlite3
from uuid import uuid4

from hub.db.store import mutation
from hub.services.time import Moment
from hub.services.tokens import tag_owner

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
            "SELECT tag, object_id FROM pending_tag ORDER BY read_wall_ms DESC LIMIT 1"
        ).fetchone()
        if pending is not None:
            db.execute(
                "UPDATE pairing_attempt SET tag=?, object_id=? WHERE id=?",
                (pending["tag"], pending["object_id"], attempt_id),
            )
            db.execute("DELETE FROM pending_tag WHERE tag=?", (pending["tag"],))
    return attempt_id


def receive(
    db: sqlite3.Connection,
    attempt_id: str | None,
    tag: str,
    now: Moment,
    object_id: str | None = None,
) -> None:
    with mutation(db):
        registered = db.execute(
            "SELECT 1 FROM token_pairing WHERE nfc_id=?", (tag,)
        ).fetchone() is not None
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
            db.execute("DELETE FROM pending_tag WHERE tag=?", (tag,))
            db.execute(
                "UPDATE pairing_attempt SET tag=?, object_id=? WHERE id=?",
                (tag, object_id, attempt["id"]),
            )
            return
        if attempt_id is not None or registered:
            return
        db.execute(
            "INSERT INTO pending_tag (tag, read_wall_ms, object_id) VALUES (?,?,?)"
            " ON CONFLICT(tag) DO UPDATE SET read_wall_ms=excluded.read_wall_ms,"
            " object_id=excluded.object_id",
            (tag, now.wall_ms, object_id),
        )


def tag_read(db: sqlite3.Connection, attempt_id: str) -> dict[str, str] | None:
    row = db.execute(
        "SELECT tag, object_id FROM pairing_attempt WHERE id=?", (attempt_id,)
    ).fetchone()
    if row is None or row["tag"] is None:
        return None
    if taken := tag_owner(db, row["tag"]):
        return {"tag": row["tag"], "object": "", "error": taken}
    found = (
        db.execute("SELECT name FROM object WHERE id=?", (row["object_id"],)).fetchone()
        if row["object_id"]
        else None
    )
    return {"tag": row["tag"], "object": found["name"] if found else ""}


def tag_for(db: sqlite3.Connection, attempt_id: str) -> str | None:
    row = db.execute("SELECT tag FROM pairing_attempt WHERE id=?", (attempt_id,)).fetchone()
    return None if row is None else row["tag"]


def expire(db: sqlite3.Connection, now: Moment) -> None:
    db.execute("DELETE FROM pairing_attempt WHERE expires_wall_ms<=?", (now.wall_ms,))
    db.execute(
        "DELETE FROM pending_tag WHERE read_wall_ms<=?"
        " OR tag IN (SELECT nfc_id FROM token_pairing)",
        (now.wall_ms - ATTEMPT_MS,),
    )
