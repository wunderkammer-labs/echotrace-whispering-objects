import sqlite3
from dataclasses import dataclass
from typing import cast
from uuid import uuid4

from hub.db.store import mutation
from hub.services.activity import log_activity
from hub.services.cards import sync_reminder
from hub.services.exhibit import draft_whisper_gaps
from hub.services.node_faults import fault_words
from hub.services.time import Moment
from hub.services.visits import installation, previous_operation, remember_operation

NAME_BLANK = "Enter a name for the story."
STORY_EXISTS = "This installation already has a story."
NO_STORY = "There is no story yet."
ORDER_STALE = "The story objects changed. Open Story order again to continue."
RENAME_STALE = "The story changed. Open Rename story again to continue."

STATUS_READY = "ready"
STATUS_UNASSIGNED = "unassigned"
STATUS_NOT_RESPONDING = "not_responding"


class StoryError(ValueError):
    pass


def current(db: sqlite3.Connection) -> sqlite3.Row | None:
    story_id = installation(db)["story_id"]
    if story_id is None:
        return None
    row = db.execute("SELECT * FROM story WHERE id=?", (story_id,)).fetchone()
    return cast(sqlite3.Row | None, row)


def require(db: sqlite3.Connection) -> sqlite3.Row:
    story = current(db)
    if story is None:
        raise StoryError(NO_STORY)
    return story


def revision(db: sqlite3.Connection, story_id: str) -> int:
    row = db.execute("SELECT revision FROM story WHERE id=?", (story_id,)).fetchone()
    if row is None:
        raise StoryError(NO_STORY)
    return int(row[0])


def create(
    db: sqlite3.Connection,
    *,
    name: str,
    operation: str,
    actor_id: str | None = None,
    now: Moment,
) -> str:
    body = (name.strip(),)
    cleaned = name.strip()
    if not cleaned:
        raise StoryError(NAME_BLANK)
    with mutation(db):
        remembered = previous_operation(db, operation, "story_create", body)
        if remembered is not None:
            return remembered
        if installation(db)["story_id"] is not None:
            raise StoryError(STORY_EXISTS)
        story_id = str(uuid4())
        db.execute("INSERT INTO story(id,name) VALUES (?,?)", (story_id, cleaned))
        db.execute("UPDATE installation SET story_id=? WHERE id=1", (story_id,))
        log_activity(
            db, now.wall_ms, "story_created",
            {"story": story_id, "name": cleaned}, actor_id=actor_id,
        )
        remember_operation(db, operation, "story_create", body, story_id, now)
    return story_id


def rename(
    db: sqlite3.Connection,
    *,
    name: str,
    operation: str,
    actor_id: str | None = None,
    now: Moment,
    expected: tuple[str, int | None] | None = None,
) -> str:
    cleaned = name.strip()
    if not cleaned:
        raise StoryError(NAME_BLANK)
    with mutation(db):
        body = (expected, cleaned)
        remembered = previous_operation(db, operation, "story_rename", body)
        if remembered is not None:
            return remembered
        story = require(db)
        if expected is not None and expected != (story["id"], story["revision"]):
            raise StoryError(RENAME_STALE)
        db.execute("UPDATE story SET name=? WHERE id=?", (cleaned, story["id"]))
        sync_reminder(db, now)
        log_activity(
            db, now.wall_ms, "story_renamed",
            {"story": story["id"], "old": story["name"], "new": cleaned}, actor_id=actor_id,
        )
        remember_operation(db, operation, "story_rename", body, story["id"], now)
    return str(story["id"])


def save_order(
    db: sqlite3.Connection,
    *,
    object_ids: list[str],
    operation: str,
    actor_id: str | None = None,
    now: Moment,
    expected: tuple[str, int | None] | None = None,
) -> None:
    with mutation(db):
        body = (expected, object_ids)
        remembered = previous_operation(db, operation, "story_order", body)
        if remembered is not None:
            return
        story = require(db)
        if expected is not None and expected != (story["id"], story["revision"]):
            raise StoryError(ORDER_STALE)
        stored = db.execute(
            "SELECT id,position FROM object WHERE story_id=? AND role='whisper'"
            " AND removed_ms IS NULL ORDER BY position",
            (story["id"],),
        ).fetchall()
        if not object_ids or sorted(object_ids) != sorted(row["id"] for row in stored):
            raise StoryError(ORDER_STALE)
        shift = db.execute(
            "SELECT COALESCE(MAX(position),-1)+1 FROM object"
            " WHERE story_id=? AND removed_ms IS NULL",
            (story["id"],),
        ).fetchone()[0]
        marks = ",".join("?" for _ in object_ids)
        db.execute(
            f"UPDATE object SET position=position+? WHERE id IN ({marks})", (shift, *object_ids)
        )
        for object_id, target in zip(object_ids, (row["position"] for row in stored)):
            db.execute("UPDATE object SET position=? WHERE id=?", (target, object_id))
        log_activity(db, now.wall_ms, "story_reordered", {"story": story["id"]}, actor_id=actor_id)
        remember_operation(db, operation, "story_order", body, story["id"], now)


@dataclass(frozen=True)
class StoryObject:
    id: str
    name: str
    location: str
    role: str
    status: str
    attention: bool
    missing_file: bool
    fault_label: str = ""


def object_states(db: sqlite3.Connection, story_id: str) -> dict[str, StoryObject]:
    rows = db.execute(
        "SELECT o.id,o.name,o.location,o.role,"
        " (SELECT 1 FROM object_node a WHERE a.object_id=o.id) AS assigned,"
        " (SELECT 1 FROM active_issue ai JOIN issue_fact f ON f.id=ai.fact_id"
        "   WHERE f.object_id=o.id) AS attention"
        " FROM object o WHERE o.story_id=? AND o.removed_ms IS NULL ORDER BY o.position",
        (story_id,),
    ).fetchall()
    silent = {
        row["object_id"]
        for row in db.execute(
            "SELECT f.object_id AS object_id FROM active_issue ai JOIN issue_fact f"
            " ON f.id=ai.fact_id WHERE f.kind='not_responding'"
        ).fetchall()
    }
    faults = {
        row["id"]: words.label
        for row in db.execute(
            "SELECT o.id,o.role,s.fault FROM object o JOIN object_node a ON a.object_id=o.id"
            " JOIN node_state s ON s.node_id=a.node_id WHERE o.story_id=?",
            (story_id,),
        ).fetchall()
        if (words := fault_words(row["fault"], row["role"])) is not None
    }
    missing = draft_whisper_gaps(db, story_id)
    states: dict[str, StoryObject] = {}
    for row in rows:
        status = STATUS_READY
        if not row["assigned"]:
            status = STATUS_UNASSIGNED
        elif row["id"] in silent:
            status = STATUS_NOT_RESPONDING
        states[row["id"]] = StoryObject(
            id=row["id"],
            name=row["name"],
            location=row["location"],
            role=row["role"],
            status=status,
            attention=bool(row["attention"]),
            missing_file=row["id"] in missing,
            fault_label=faults.get(row["id"], "") if status == STATUS_NOT_RESPONDING else "",
        )
    return states


def language_chips(db: sqlite3.Connection, story_id: str) -> list[str]:
    return [
        row["tag"]
        for row in db.execute(
            "SELECT l.tag FROM language l"
            " LEFT JOIN story s ON s.id=l.story_id AND s.main_language_id=l.id"
            " WHERE l.story_id=? AND l.removed_ms IS NULL"
            " ORDER BY (s.main_language_id=l.id) DESC, l.rowid",
            (story_id,),
        ).fetchall()
    ]
