import sqlite3
from uuid import uuid4

from hub.db.store import mutation
from hub.services.node_faults import object_fault
from hub.services.time import Moment

NO_MAIN_LANGUAGE = "The story has no main language yet."
NO_RECORDING = "No recording saved in the main language yet."
NO_CONCLUSION = "No conclusion saved in the main language yet."


def refusal(db: sqlite3.Connection, object_id: str) -> str | None:
    row = db.execute(
        "SELECT o.role, s.main_language_id FROM object o JOIN story s ON s.id=o.story_id"
        " WHERE o.id=?",
        (object_id,),
    ).fetchone()
    if row is None or row["main_language_id"] is None:
        return NO_MAIN_LANGUAGE
    purpose = "conclusion" if row["role"] == "mystery" else "whisper"
    saved = db.execute(
        "SELECT 1 FROM content_revision WHERE object_id=? AND language_id=? AND purpose=?"
        " AND current=1 AND audio_digest IS NOT NULL",
        (object_id, row["main_language_id"], purpose),
    ).fetchone()
    if saved is None:
        return NO_CONCLUSION if purpose == "conclusion" else NO_RECORDING
    return None


def request(
    db: sqlite3.Connection, object_id: str, account_id: str, now: Moment,
    *, intent: str = "audible",
) -> str:
    test_id = str(uuid4())
    with mutation(db):
        db.execute(
            "INSERT INTO staff_test (id, object_id, requested_wall_ms, requested_by, intent)"
            " VALUES (?,?,?,?,?)",
            (test_id, object_id, now.wall_ms, account_id, intent),
        )
    return test_id


def intent_for(
    db: sqlite3.Connection, test_id: str, object_id: str, account_id: str,
) -> str | None:
    row = db.execute(
        "SELECT intent FROM staff_test WHERE id=? AND object_id=? AND requested_by=?",
        (test_id, object_id, account_id),
    ).fetchone()
    return str(row["intent"]) if row else None


def state(db: sqlite3.Connection, test_id: str) -> str:
    row = db.execute(
        "SELECT dispatched_wall_ms, check_id FROM staff_test WHERE id=?", (test_id,)
    ).fetchone()
    if row is None:
        return "gone"
    if row["dispatched_wall_ms"] is None:
        return "testing"
    if row["check_id"] is None:
        return "did_not_answer"
    check = db.execute(
        "SELECT state FROM object_check WHERE id=?", (row["check_id"],)
    ).fetchone()
    if check is None or check["state"] in ("failed", "expired"):
        return "did_not_answer"
    if check["state"] in ("pending", "playing"):
        return "testing"
    return "played"


def report(
    db: sqlite3.Connection, test_id: str, object_name: str, role: str,
    *, intent: str = "audible", object_id: str | None = None,
) -> dict[str, str]:
    outcome = state(db, test_id)
    finished = outcome == "did_not_answer" or (outcome == "played" and intent == "readiness")
    fault = object_fault(db, object_id) if finished and object_id else None
    if fault is not None:
        return {
            "state": "did_not_answer",
            "message": f"{object_name} {fault.problem}. {fault.check}",
            "tone": "error",
        }
    if outcome == "played" and intent == "readiness":
        return {
            "state": "responded",
            "message": f"{object_name} responded.",
            "tone": "success",
        }
    if outcome == "played":
        played = "conclusion" if role == "mystery" else "whisper"
        return {
            "state": outcome,
            "message": f"{object_name} played its {played}.",
            "tone": "success",
        }
    if outcome == "did_not_answer":
        return {
            "state": outcome,
            "message": f"{object_name} didn’t answer. Check its power and network, then reconnect.",
            "tone": "error",
        }
    return {"state": outcome}
