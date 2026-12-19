import json
import sqlite3
from hashlib import sha256
from uuid import uuid4

from hub.services.time import DAY_MS, Moment

ENDED_CHECKOUT = "ended"


def digest_request(body: object) -> str:
    return sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def previous_operation(
    db: sqlite3.Connection,
    operation: str,
    kind: str,
    body: object,
) -> str | None:
    row = db.execute(
        "SELECT kind,request_digest,result FROM staff_operation WHERE id=?",
        (operation,),
    ).fetchone()
    if row is None:
        return None
    if row["kind"] == "checkout" and row["result"] == ENDED_CHECKOUT:
        raise ValueError("That checkout has already ended")
    if row["kind"] != kind or row["request_digest"] != digest_request(body):
        raise ValueError("Operation ID has already been used for different input")
    return str(row["result"])


def end_checkout_receipt(db: sqlite3.Connection, token: str) -> None:
    languages = [row[0] for row in db.execute("SELECT id FROM language")]
    digests = [digest_request((token, language)) for language in languages]
    db.executemany(
        "UPDATE staff_operation SET request_digest='',result=? "
        "WHERE kind='checkout' AND request_digest=?",
        [(ENDED_CHECKOUT, digest) for digest in digests],
    )


def remember_operation(
    db: sqlite3.Connection,
    operation: str,
    kind: str,
    body: object,
    result: str,
    now: Moment,
) -> None:
    db.execute(
        "INSERT INTO staff_operation VALUES (?,?,?,?,?,?)",
        (operation, kind, digest_request(body), result, now.boot, now.mono_ms + DAY_MS),
    )


def installation(db: sqlite3.Connection) -> sqlite3.Row:
    row: sqlite3.Row | None = db.execute("SELECT * FROM installation WHERE id=1").fetchone()
    if row is None:
        raise ValueError("Hub has not been initialised")
    return row


def record(
    db: sqlite3.Connection,
    event_id: str,
    kind: str,
    story: str,
    occurred: Moment,
    received: Moment,
    timezone: str,
    journey: str | None = None,
    object_id: str | None = None,
    language: str | None = None,
) -> None:
    _, _, offset = occurred.local(timezone)
    db.execute(
        "INSERT INTO report_event VALUES (?,?,?,?,?,?,?,?,?,?)",
        (
            event_id,
            story,
            journey,
            object_id,
            language,
            kind,
            occurred.wall_ms,
            received.wall_ms,
            timezone,
            offset,
        ),
    )


def checkout(
    db: sqlite3.Connection,
    token: str,
    language: str,
    now: Moment,
) -> str:
    current = installation(db)
    if not current["is_open"]:
        raise ValueError("The exhibit is closed")
    available = db.execute(
        "SELECT generation FROM token WHERE id=? AND state='desk' AND reconcile=0",
        (token,),
    ).fetchone()
    if available is None:
        raise ValueError("Token is not at the desk")
    lang = db.execute(
        "SELECT name FROM language WHERE id=? AND story_id=? AND published=1",
        (language, current["story_id"]),
    ).fetchone()
    if lang is None:
        raise ValueError("Choose a published language")
    journey = str(uuid4())
    story = current["story_id"]
    day, hour, offset = now.local(current["timezone"])
    db.execute(
        """
        INSERT INTO journey
        (id,story_id,checkout_language_id,checkout_language_name,checkout_ms,checkout_day,
         checkout_hour,timezone,offset_minutes,checkout_boot,checkout_mono_ms,checkout_confirmed)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            journey,
            story,
            language,
            lang["name"],
            now.wall_ms,
            day,
            hour,
            current["timezone"],
            offset,
            now.boot,
            now.mono_ms,
            now.confirmed,
        ),
    )
    generation = available["generation"] + 1
    db.execute(
        "UPDATE token SET state='out',generation=?,status_ms=? WHERE id=?",
        (generation, now.wall_ms, token),
    )
    eligibility = advance_eligibility(db)
    db.execute(
        "INSERT INTO active_visit VALUES (?,?,?,?,?)",
        (token, journey, generation, language, eligibility),
    )
    db.execute(
        """
        INSERT INTO daily_total(story_id,day,language_id,started) VALUES (?,?,?,1)
        ON CONFLICT(story_id,day,language_id) DO UPDATE SET started=started+1
        """,
        (story, day, language),
    )
    record(db, str(uuid4()), "checkout", story, now, now, current["timezone"], journey)
    return journey


def advance_eligibility(db: sqlite3.Connection) -> int:
    (epoch,) = db.execute(
        "UPDATE installation SET eligibility_epoch=eligibility_epoch+1 WHERE id=1 "
        "RETURNING eligibility_epoch",
    ).fetchone()
    return int(epoch)


def classify_visit(
    db: sqlite3.Connection,
    journey: sqlite3.Row,
    result: str,
    reason: str,
    now: Moment,
) -> None:
    if journey["result"] != "in_progress":
        return
    started = Moment(
        journey["checkout_ms"],
        journey["checkout_mono_ms"],
        journey["checkout_boot"],
        bool(journey["checkout_confirmed"]),
    )
    duration = now.elapsed(started)
    if reason == "restore":
        db.execute(
            "UPDATE journey SET result=?,end_reason=?,administrative_end_ms=? WHERE id=?",
            (result, reason, now.wall_ms, journey["id"]),
        )
    elif result == "finished":
        listening = None
        if journey["first_whisper_ms"] is not None:
            first = Moment(
                journey["first_whisper_ms"],
                journey["first_whisper_mono_ms"],
                journey["first_whisper_boot"],
                bool(journey["first_whisper_confirmed"]),
            )
            listening = now.elapsed(first)
        db.execute(
            "UPDATE journey SET result=?,end_reason=?,conclusion_ms=?,observed_end_ms=?,"
            "duration_ms=?,listening_ms=? WHERE id=?",
            (result, reason, now.wall_ms, now.wall_ms, duration, listening, journey["id"]),
        )
    else:
        db.execute(
            "UPDATE journey SET result=?,end_reason=?,observed_end_ms=?,duration_ms=? WHERE id=?",
            (result, reason, now.wall_ms, duration, journey["id"]),
        )
    db.execute(
        "UPDATE daily_total SET finished=finished+?,did_not_finish=did_not_finish+?"
        " WHERE story_id=? AND day=? AND language_id=?",
        (
            result == "finished",
            result == "did_not_finish",
            journey["story_id"],
            journey["checkout_day"],
            journey["checkout_language_id"],
        ),
    )


def release_token(
    db: sqlite3.Connection, token: str, status: str, reason: str, now: Moment
) -> None:
    row = db.execute("SELECT state FROM token WHERE id=?", (token,)).fetchone()
    if row is None or row["state"] == "retired":
        raise ValueError("Token is unavailable")
    journey = db.execute(
        "SELECT j.* FROM active_visit AS visit JOIN journey AS j ON j.id=visit.journey_id"
        " WHERE visit.token_id=?",
        (token,),
    ).fetchone()
    if journey is not None:
        db.execute(
            "UPDATE placement_fact SET removed_ms=? WHERE journey_id=? AND removed_ms IS NULL",
            (now.wall_ms, journey["id"]),
        )
        classify_visit(db, journey, "did_not_finish", reason, now)
        record(
            db,
            str(uuid4()),
            reason,
            journey["story_id"],
            now,
            now,
            journey["timezone"],
            journey["id"],
        )
    db.execute("DELETE FROM active_visit WHERE token_id=?", (token,))
    end_checkout_receipt(db, token)
    db.execute(
        "UPDATE token SET state=?,generation=generation+1,reconcile=0,status_ms=? WHERE id=?",
        (status, now.wall_ms, token),
    )
    if status == "retired":
        db.execute("DELETE FROM token_pairing WHERE token_id=?", (token,))
    advance_eligibility(db)
