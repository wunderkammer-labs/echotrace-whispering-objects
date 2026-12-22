import sqlite3
from collections.abc import Mapping
from pathlib import Path
from uuid import uuid4

from hub.db.store import mutation
from hub.services import cards, content, language_catalogue
from hub.services.activity import log_activity
from hub.services.exhibit import gaps, withdraw_published_language
from hub.services.time import Moment
from hub.services.visits import (
    previous_operation,
    remember_operation,
)

PURPOSE_WORDS = {
    "whisper": "whisper",
    "prompt": "prompt",
    "conclusion": "conclusion",
    "general": "prompt",
}

ALREADY_THERE = "is already in the story."
NAME_BLANK = "Enter a language name."
NOT_DRAFT = "A published language must be unpublished before it can be removed."
MAIN_PROTECTED = "The main language must remain published"
INCOMPLETE = "Add the missing files before publishing."
NO_OBJECTS = "Add an object first"
ALREADY_PUBLISHED = "is already published."
NOT_PUBLISHED = "is not published."
STALE = "That language is no longer in the story."


def name_of(db: sqlite3.Connection, story_id: str, language_id: str) -> str:
    row = db.execute(
        "SELECT name FROM language WHERE id=? AND story_id=? AND removed_ms IS NULL",
        (language_id, story_id),
    ).fetchone()
    if row is None:
        raise LanguageError(STALE)
    return str(row["name"])


class LanguageError(ValueError):
    pass


def rows(db: sqlite3.Connection, story_id: str) -> list[sqlite3.Row]:
    return db.execute(
        "SELECT l.id,l.tag,l.name,l.native_name,l.direction,l.published,"
        "(s.main_language_id=l.id) AS main"
        " FROM language l JOIN story s ON s.id=l.story_id"
        " WHERE l.story_id=? AND l.removed_ms IS NULL"
        " ORDER BY main DESC,l.rowid",
        (story_id,),
    ).fetchall()


def _row(db: sqlite3.Connection, story_id: str, language_id: str) -> sqlite3.Row:
    found: sqlite3.Row | None = db.execute(
        "SELECT * FROM language WHERE id=? AND story_id=? AND removed_ms IS NULL",
        (language_id, story_id),
    ).fetchone()
    if found is None:
        raise LanguageError(STALE)
    return found


def picker(
    db: sqlite3.Connection, story_id: str, query: str, *, common_only: bool = False
) -> list[dict[str, object]]:
    added = {
        language_catalogue.canonical_tag(str(row["tag"]))
        for row in rows(db, story_id) if row["tag"]
    }
    stripped = query.strip()
    common = set(language_catalogue.COMMON_TAGS)
    if common_only:
        found = language_catalogue.common()
    elif stripped:
        index = language_catalogue.by_tag()
        tags = dict.fromkeys(
            language_catalogue.canonical_tag(str(row["tag"]))
            for row in language_catalogue.search(stripped)
        )
        found = [index[tag] for tag in tags]
    else:
        found = [
            entry
            for entry in language_catalogue.entries()
            if not entry["alias_of"]
        ]
        found.sort(
            key=lambda entry: (
                0 if entry["tag"] in common else 1,
                language_catalogue.COMMON_TAGS.index(entry["tag"])
                if entry["tag"] in common
                else (entry["english"] or "").casefold(),
            )
        )
    entries = []
    for entry in found:
        label = _label(entry)
        tag = str(entry["tag"])
        group = "" if stripped else ("Common" if tag in common else label[0].upper())
        entries.append(
            {
                "tag": tag,
                "label": label,
                "group": group,
                "added": tag.casefold() in added,
            }
        )
    return entries


def _label(entry: Mapping[str, str | None]) -> str:
    english = entry["english"] or ""
    native = entry["native"]
    retired = entry.get("deprecated_year")
    if retired:
        return f"{english} · Historical registry entry ({retired})"
    if native and native != english:
        return f"{english} · {native}"
    alternate = entry.get("alternate_names")
    if alternate:
        return f"{english} · {alternate.split(' · ', 1)[0]}"
    return str(english)


def missing_text(language: sqlite3.Row, found: list[sqlite3.Row], object_count: int) -> str:
    if object_count == 0 and not language["published"]:
        return NO_OBJECTS
    primary = [row for row in found if row["purpose"] in ("whisper", "conclusion")]
    if object_count > 1 and len(primary) == object_count and not any(
        row["has_audio"] or row["has_transcript"] for row in primary
    ):
        return f"0 of {object_count} whispers, 0 of {object_count} transcripts"
    if found:
        return "Missing: " + ", ".join(
            f"{row['object_name']} {PURPOSE_WORDS[str(row['purpose'])]}" for row in found
        )
    if language["main"]:
        return "Main language"
    if language["published"]:
        return "–"
    return "Ready to publish"


def listen(db: sqlite3.Connection, story_id: str, language_id: str) -> dict[str, object]:
    found = db.execute(
        "SELECT o.id AS object_id,c.purpose,c.audio_digest FROM content_revision c"
        " JOIN object o ON o.id=c.object_id"
        " WHERE c.language_id=? AND c.current=1 AND o.role='mystery'"
        " AND o.removed_ms IS NULL AND c.purpose IN ('conclusion','general')",
        (language_id,),
    ).fetchall()
    urls: dict[str, object] = {}
    for row in found:
        if row["audio_digest"]:
            urls[str(row["purpose"])] = (
                f"/story/objects/{row['object_id']}/content/audio"
                f"?purpose={row['purpose']}&language_id={language_id}"
            )
    return {"conclusion": urls.get("conclusion"), "prompt": urls.get("general")}


def add(
    db: sqlite3.Connection,
    *,
    story_id: str,
    tag: str = "",
    name: str = "",
    direction: str = "ltr",
    operation: str,
    actor_id: str | None = None,
    now: Moment,
) -> str:
    body = (story_id, tag.strip().casefold(), name.strip().casefold(), direction)
    with mutation(db):
        remembered = previous_operation(db, operation, "language_add", body)
        if remembered is not None:
            return remembered
        if tag.strip():
            tag = language_catalogue.canonical_tag(tag.strip())
            entry = language_catalogue.by_tag().get(tag)
            if entry is None:
                raise LanguageError(NAME_BLANK)
            display = language_catalogue.name(entry)
            native = entry["native"]
            direction = language_catalogue.direction(str(entry["tag"]))
        else:
            display = name.strip()
            if not display:
                raise LanguageError(NAME_BLANK)
            if direction not in ("ltr", "rtl"):
                raise LanguageError(NAME_BLANK)
            native = None
        identity = {value.casefold() for value in (display, tag.strip()) if value}
        if any(
            str(value).casefold() in identity
            for existing in rows(db, story_id)
            for value in (existing["name"], existing["tag"])
            if value
        ):
            raise LanguageError(f"{display} {ALREADY_THERE}")
        language_id = str(uuid4())
        db.execute(
            "INSERT INTO language(id,story_id,tag,name,native_name,direction)"
            " VALUES (?,?,?,?,?,?)",
            (language_id, story_id, tag.strip() or None, display, native, direction),
        )
        log_activity(
            db, now.wall_ms, "language_added",
            {"story": story_id, "language": language_id}, actor_id=actor_id,
        )
        remember_operation(db, operation, "language_add", body, language_id, now)
    return language_id


def publish(
    db: sqlite3.Connection,
    *,
    story_id: str,
    language_id: str,
    operation: str,
    actor_id: str | None = None,
    now: Moment,
) -> None:
    body = (story_id, language_id)
    with mutation(db):
        if previous_operation(db, operation, "language_publish", body) is not None:
            return
        language = _row(db, story_id, language_id)
        if language["published"]:
            raise LanguageError(f"{language['name']} {ALREADY_PUBLISHED}")
        if gaps(db, story_id).get(str(language["id"])):
            raise LanguageError(INCOMPLETE)
        if not db.execute(
            "SELECT 1 FROM object WHERE story_id=? AND removed_ms IS NULL", (story_id,)
        ).fetchone():
            raise LanguageError(f"{NO_OBJECTS}, then publish.")
        db.execute("UPDATE language SET published=1 WHERE id=?", (language_id,))
        main = db.execute(
            "SELECT main_language_id FROM story WHERE id=?", (story_id,)
        ).fetchone()
        if main is not None and main["main_language_id"] is None:
            db.execute(
                "UPDATE story SET main_language_id=? WHERE id=?", (language_id, story_id)
            )
        db.execute("UPDATE installation SET content_epoch=content_epoch+1 WHERE id=1")
        log_activity(
            db, now.wall_ms, "language_published",
            {"story": story_id, "language": language_id}, actor_id=actor_id,
        )
        remember_operation(db, operation, "language_publish", body, language_id, now)


def unpublish_summary(
    db: sqlite3.Connection, story_id: str, language_id: str
) -> dict[str, object]:
    language = _row(db, story_id, language_id)
    if not language["published"]:
        raise LanguageError(f"{language['name']} {NOT_PUBLISHED}")
    main = db.execute(
        "SELECT main_language_id FROM story WHERE id=?", (story_id,)
    ).fetchone()
    fallback = str(main["main_language_id"]) if main else ""
    fallback_name = str(_row(db, story_id, fallback)["name"]) if fallback else ""
    tokens = db.execute(
        "SELECT COUNT(*) AS n FROM active_visit WHERE language_id=?", (language_id,)
    ).fetchone()["n"]
    use_on_cards = db.execute(
        "SELECT 1 FROM card_preferences WHERE story_id=? AND language_id=?",
        (story_id, language_id),
    ).fetchone()
    return {
        "name": str(language["name"]),
        "fallback": fallback_name,
        "fallback_id": fallback,
        "tokens": int(tokens),
        "used_on_cards": use_on_cards is not None,
    }


def unpublish(
    db: sqlite3.Connection,
    *,
    story_id: str,
    language_id: str,
    operation: str,
    actor_id: str | None = None,
    now: Moment,
) -> int:
    body = (story_id, language_id)
    with mutation(db):
        remembered = previous_operation(db, operation, "language_unpublish", body)
        if remembered is not None:
            return int(remembered)
        language = _row(db, story_id, language_id)
        if not language["published"]:
            raise LanguageError(f"{language['name']} {NOT_PUBLISHED}")
        story = db.execute(
            "SELECT main_language_id FROM story WHERE id=?", (story_id,)
        ).fetchone()
        if str(story["main_language_id"] or "") == language_id:
            raise LanguageError(MAIN_PROTECTED)
        if story["main_language_id"] is None:
            raise LanguageError(MAIN_PROTECTED)
        tokens = withdraw_published_language(db, story_id, language_id, story["main_language_id"])
        english = db.execute(
            "SELECT id FROM language WHERE story_id=? AND lower(tag)='en' AND published=1",
            (story_id,),
        ).fetchone()
        card_language = str(english["id"]) if english else str(story["main_language_id"])
        db.execute(
            "UPDATE card_preferences SET language_id=? WHERE story_id=? AND language_id=?",
            (card_language, story_id, language_id),
        )
        cards.sync_reminder(db, now)
        log_activity(
            db, now.wall_ms, "language_unpublished",
            {"story": story_id, "language": language_id, "tokens": tokens},
            actor_id=actor_id,
        )
        remember_operation(db, operation, "language_unpublish", body, str(tokens), now)
    return tokens


def make_main(
    db: sqlite3.Connection,
    *,
    story_id: str,
    language_id: str,
    operation: str,
    actor_id: str | None = None,
    now: Moment,
) -> None:
    body = (story_id, language_id)
    with mutation(db):
        if previous_operation(db, operation, "language_main", body) is not None:
            return
        language = _row(db, story_id, language_id)
        if not language["published"]:
            raise LanguageError(f"{language['name']} {NOT_PUBLISHED}")
        db.execute(
            "UPDATE story SET main_language_id=? WHERE id=?", (language_id, story_id)
        )
        db.execute("UPDATE installation SET content_epoch=content_epoch+1 WHERE id=1")
        log_activity(
            db, now.wall_ms, "language_main_changed",
            {"story": story_id, "language": language_id}, actor_id=actor_id,
        )
        remember_operation(db, operation, "language_main", body, language_id, now)


def remove_summary(
    db: sqlite3.Connection, story_id: str, language_id: str
) -> dict[str, object]:
    language = _row(db, story_id, language_id)
    if language["published"]:
        raise LanguageError(NOT_DRAFT)
    counts = db.execute(
        "SELECT COUNT(audio_digest) AS recordings, COUNT(transcript_digest) AS transcripts"
        " FROM content_revision WHERE language_id=? AND current=1",
        (language_id,),
    ).fetchone()
    history = db.execute(
        "SELECT 1 FROM journey WHERE checkout_language_id=?"
        " UNION ALL SELECT 1 FROM playback_fact WHERE language_id=? LIMIT 1",
        (language_id, language_id),
    ).fetchone()
    return {
        "name": str(language["name"]),
        "recordings": int(counts["recordings"]),
        "transcripts": int(counts["transcripts"]),
        "was_used": history is not None,
    }


def remove(
    db: sqlite3.Connection,
    *,
    story_id: str,
    language_id: str,
    assets: Path,
    operation: str,
    actor_id: str | None = None,
    now: Moment,
) -> str:
    body = (story_id, language_id)
    with mutation(db):
        remembered = previous_operation(db, operation, "language_remove", body)
        if remembered is not None:
            return remembered
        language = _row(db, story_id, language_id)
        if language["published"]:
            raise LanguageError(NOT_DRAFT)
        referenced = db.execute(
            "SELECT 1 FROM journey WHERE story_id=? AND checkout_language_id=?"
            " UNION ALL SELECT 1 FROM placement_fact WHERE selected_language_id=?"
            " UNION ALL SELECT 1 FROM playback_fact WHERE language_id=? LIMIT 1",
            (story_id, language_id, language_id, language_id),
        ).fetchone()
        if referenced:
            db.execute(
                "UPDATE language SET tag=NULL,native_name=NULL,removed_ms=? WHERE id=?",
                (now.wall_ms, language_id),
            )
        db.execute("DELETE FROM card_language_copy WHERE language_id=?", (language_id,))
        db.execute("DELETE FROM card_language_heading WHERE language_id=?", (language_id,))
        db.execute("UPDATE content_revision SET current=0 WHERE language_id=?", (language_id,))
        content.reclaim_revisions(db, assets)
        if not referenced:
            db.execute("DELETE FROM language WHERE id=? AND story_id=?", (language_id, story_id))
        db.execute("UPDATE installation SET content_epoch=content_epoch+1 WHERE id=1")
        log_activity(
            db, now.wall_ms, "language_removed",
            {"story": story_id, "language": language_id, "name": language["name"]},
            actor_id=actor_id,
        )
        name = str(language["name"])
        remember_operation(db, operation, "language_remove", body, name, now)
    content.reclaim_revisions(db, assets)
    return name
