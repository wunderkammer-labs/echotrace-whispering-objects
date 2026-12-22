import sqlite3

from hub.db.store import mutation
from hub.services.selection import decide
from hub.services.time import Moment
from hub.services.visits import classify_visit
from shared.mqtt_topics import identifier

PLAY_STARTED = {
    "playback.started": "whisper",
    "prompt.started": "prompt",
    "conclusion.started": "conclusion",
}


def placement(
    db: sqlite3.Connection,
    context: sqlite3.Row,
    body: dict[str, object],
    now: Moment,
    removing: bool,
) -> None:
    if context["role"] != "mystery":
        raise ValueError("That object has no visitor reader")
    placement_id = identifier(body.get("placement"))
    if removing:
        changed = db.execute(
            "UPDATE placement_fact SET removed_ms=? WHERE id=? AND node_id=?"
            " AND journey_id=? AND removed_ms IS NULL",
            (now.wall_ms, placement_id, context["node_id"], context["journey"]),
        ).rowcount
        if not changed:
            raise ValueError("Placement is no longer active")
    else:
        revision = None
        language = None
        kind = None
        choice = decide(db, context["journey"])
        if choice is not None:
            kind = "conclusion" if choice["kind"] == "conclusion" else "prompt"
            revision = choice["revision"]
            language = choice["language"]
        with mutation(db):
            db.execute(
                "UPDATE placement_fact SET removed_ms=? WHERE node_id=? AND removed_ms IS NULL",
                (now.wall_ms, context["node_id"]),
            )
            db.execute(
                """
                INSERT INTO placement_fact(id,journey_id,node_id,placed_ms,instructed_ms,
                    selected_revision_id,selected_kind,selected_language_id,outcome)
                VALUES (?,?,?,?,?,?,?,?,?)
                """,
                (
                    placement_id,
                    context["journey"],
                    context["node_id"],
                    now.wall_ms,
                    None if kind is None else now.wall_ms,
                    revision,
                    kind,
                    language,
                    None if kind is not None else "silent",
                ),
            )


def current_placement(db: sqlite3.Connection, key: str, context: sqlite3.Row) -> None:
    allowed = db.execute(
        "SELECT 1 FROM placement_fact WHERE id=? AND journey_id=? AND node_id=?"
        " AND removed_ms IS NULL",
        (key, context["journey"], context["node_id"]),
    ).fetchone()
    if allowed is None:
        raise ValueError("Placement is inactive")


def begin_playback(
    db: sqlite3.Connection,
    context: sqlite3.Row,
    body: dict[str, object],
    now: Moment,
    kind: str,
) -> None:
    language = identifier(body.get("language"))
    revision = identifier(body.get("version"))
    playback = identifier(body.get("playback"))
    if context["language_id"] != language:
        raise ValueError("Playback language is stale")
    details = db.execute(
        """
        SELECT c.object_id,c.purpose FROM content_revision c JOIN language l ON l.id=c.language_id
        WHERE c.id=? AND c.language_id=? AND c.story_id=? AND l.published=1
          AND (c.current=1 OR EXISTS (SELECT 1 FROM placement_fact f
            WHERE f.selected_revision_id=c.id AND f.id=? AND f.removed_ms IS NULL))
          AND c.audio_digest IS NOT NULL AND c.transcript_digest IS NOT NULL
        """,
        (
            revision, language, context["story_id"],
            body.get("placement") if kind != "whisper" else None,
        ),
    ).fetchone()
    purpose = details["purpose"] if details is not None else None
    if purpose not in ({"prompt", "general"} if kind == "prompt" else {kind}):
        raise ValueError("Playback version is unavailable")
    if details["object_id"] != context["object_id"] and purpose != "prompt":
        raise ValueError("Playback version belongs to a different object")
    if (context["role"] == "whisper") != (kind == "whisper"):
        raise ValueError("Playback kind does not match the node’s object")
    db.execute(
        "INSERT OR IGNORE INTO playback_fact(id,object_id,revision_id,language_id,started_ms,kind)"
        " VALUES (?,?,?,?,?,?)",
        (playback, context["object_id"], revision, language, now.wall_ms, purpose),
    )
    matches = db.execute(
        "SELECT 1 FROM playback_fact WHERE id=? AND object_id=? AND revision_id=?"
        " AND language_id=? AND ended_ms IS NULL",
        (playback, context["object_id"], revision, language),
    ).fetchone()
    if matches is None:
        raise ValueError("Playback ID is already bound")
    db.execute(
        "INSERT INTO playback_listener VALUES (?,?)",
        (playback, context["journey"]),
    )
    if kind == "whisper":
        first_whisper(db, context, now)
    else:
        record_ending(db, context, body, details["object_id"], kind, now)


def first_whisper(db: sqlite3.Connection, context: sqlite3.Row, now: Moment) -> None:
    db.execute(
        """
        UPDATE journey SET first_whisper_ms=?,first_whisper_mono_ms=?,first_whisper_boot=?,
               first_whisper_confirmed=? WHERE id=? AND first_whisper_ms IS NULL
        """,
        (now.wall_ms, now.mono_ms, now.boot, now.confirmed, context["journey"]),
    )
    mark_object(db, context, "started")


def record_ending(
    db: sqlite3.Connection,
    context: sqlite3.Row,
    body: dict[str, object],
    source_object: str,
    kind: str,
    now: Moment,
) -> None:
    key = identifier(body.get("placement"))
    current_placement(db, key, context)
    changed = db.execute(
        "UPDATE placement_fact SET outcome=?,prompt_object_id=?,playback_id=?"
        " WHERE id=? AND outcome IS NULL"
        " AND selected_kind=? AND selected_revision_id=? AND selected_language_id=?",
        (
            kind,
            source_object if kind == "prompt" and source_object != context["object_id"] else None,
            body["playback"],
            key,
            kind,
            body["version"],
            body["language"],
        ),
    ).rowcount
    if not changed:
        raise ValueError("Placement already has an outcome or mismatched selection")
    if kind == "conclusion":
        journey = db.execute("SELECT * FROM journey WHERE id=?", (context["journey"],)).fetchone()
        classify_visit(db, journey, "finished", "conclusion", now)
    else:
        db.execute(
            """
            INSERT INTO placement_missing
            SELECT ?,o.id FROM object o
            LEFT JOIN journey_object facts ON facts.journey_id=? AND facts.object_id=o.id
            WHERE o.story_id=? AND o.role='whisper' AND o.removed_ms IS NULL
              AND coalesce(facts.heard,0)=0
            """,
            (key, context["journey"], context["story_id"]),
        )


def journey_finished(db: sqlite3.Connection, journey_id: str) -> bool:
    row = db.execute("SELECT result FROM journey WHERE id=?", (journey_id,)).fetchone()
    return row is not None and row["result"] == "finished"


def mark_object(db: sqlite3.Connection, context: sqlite3.Row, flag: str) -> None:
    if flag not in {"noticed", "started", "heard"}:
        raise ValueError("Unknown object fact")
    if journey_finished(db, context["journey"]):
        return
    db.execute(
        f"""
        INSERT INTO journey_object(journey_id,object_id,object_name,location,{flag})
        VALUES (?,?,?,?,1) ON CONFLICT(journey_id,object_id) DO UPDATE SET {flag}=1
        """,
        (context["journey"], context["object_id"], context["name"], context["location"]),
    )


def continue_playback(
    db: sqlite3.Connection,
    context: sqlite3.Row,
    body: dict[str, object],
    now: Moment,
    event_id: str,
    kind: str,
) -> None:
    playback = identifier(body.get("playback"))
    fact = db.execute(
        """
        SELECT p.*,l.journey_id AS listener FROM playback_fact p LEFT JOIN playback_listener l
          ON l.playback_id=p.id AND l.journey_id=?
        WHERE p.id=? AND p.object_id=? AND p.revision_id=? AND p.language_id=?
          AND p.ended_ms IS NULL
        """,
        (
            context["journey"],
            playback,
            context["object_id"],
            identifier(body.get("version")),
            identifier(body.get("language")),
        ),
    ).fetchone()
    if fact is None:
        raise ValueError("This playback is no longer available")
    if fact["kind"] != "whisper":
        link = db.execute(
            "SELECT 1 FROM placement_fact WHERE id=? AND playback_id=? AND journey_id=?"
            " AND node_id=? AND removed_ms IS NULL",
            (identifier(body.get("placement")), playback, context["journey"], context["node_id"]),
        ).fetchone()
        if link is None or kind != "playback.ended":
            raise ValueError("Private playback does not match its placement")
    if kind == "playback.late_arrival":
        if fact["listener"] is not None:
            raise ValueError("The visitor was already listening")
        db.execute("UPDATE playback_fact SET waited=1 WHERE id=?", (playback,))
    elif fact["listener"] is None:
        raise ValueError("The visit was not eligible at playback start")
    elif kind == "playback.ended":
        db.execute("UPDATE playback_fact SET ended_ms=? WHERE id=?", (now.wall_ms, playback))
    elif fact["kind"] == "whisper":
        if journey_finished(db, context["journey"]):
            return
        mark_object(db, context, "heard")
        db.execute(
            "INSERT INTO journey_step VALUES (?,?,?,?,?)",
            (event_id, context["journey"], context["object_id"], playback, now.wall_ms),
        )
    else:
        raise ValueError("Only whispers can earn heard credit")
