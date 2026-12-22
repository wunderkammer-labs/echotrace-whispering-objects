import sqlite3
from pathlib import Path
from uuid import uuid4

from hub.db.store import mutation
from hub.services.activity import log_activity
from hub.services.assets import asset_path
from hub.services.clock_state import mark_confirmed
from hub.services.revocations import queue_close
from hub.services.time import Moment
from hub.services.visits import (
    advance_eligibility,
    checkout,
    installation,
    previous_operation,
    record,
    release_token,
    remember_operation,
)


def ready_to_open(db: sqlite3.Connection, story: str) -> bool:
    found = db.execute(
        """
        SELECT s.main_language_id FROM story s
        JOIN object o ON o.story_id=s.id AND o.role='mystery' AND o.removed_ms IS NULL
        JOIN object w ON w.story_id=s.id AND w.role='whisper' AND w.removed_ms IS NULL
        JOIN language l ON l.id=s.main_language_id AND l.published=1
        WHERE s.id=?
        """,
        (story,),
    ).fetchone()
    if found is None:
        return False
    return not incomplete_objects(db, story)


REQUIREMENTS = """
    WITH requirements(id,story_id,purpose,one_language) AS (
        SELECT id,story_id,'whisper',NULL FROM object
            WHERE removed_ms IS NULL AND role='whisper'
        UNION ALL
        SELECT id,story_id,'general',NULL FROM object
            WHERE removed_ms IS NULL AND role='mystery'
        UNION ALL
        SELECT id,story_id,'conclusion',NULL FROM object
            WHERE removed_ms IS NULL AND role='mystery'
        UNION ALL
        SELECT DISTINCT o.id,o.story_id,'prompt',c.language_id FROM content_revision c
        JOIN object o ON o.id=c.object_id WHERE c.purpose='prompt' AND c.current=1
            AND o.removed_ms IS NULL
    )
"""


def _gaps(
    db: sqlite3.Connection,
    story: str,
    language_id: str | None = None,
    published_only: bool = True,
) -> list[sqlite3.Row]:
    sql = (
        REQUIREMENTS
        + """
        SELECT l.id AS language_id,r.id AS object_id,o.name AS object_name,r.purpose,l.published,
               c.audio_digest IS NOT NULL AS has_audio,
               c.transcript_digest IS NOT NULL AS has_transcript
        FROM requirements r
        JOIN language l ON l.story_id=r.story_id AND l.removed_ms IS NULL
          AND (r.one_language IS NULL OR l.id=r.one_language)
        JOIN object o ON o.id=r.id
        LEFT JOIN content_revision c ON c.object_id=r.id AND c.language_id=l.id
          AND c.purpose=r.purpose AND c.current=1
        WHERE r.story_id=? AND (c.audio_digest IS NULL OR c.transcript_digest IS NULL)
        """
    )
    params: list[object] = [story]
    if published_only:
        sql += " AND l.published=1"
    if language_id is not None:
        sql += " AND l.id=?"
        params.append(language_id)
    return db.execute(sql + " ORDER BY o.position,r.purpose,l.id", params).fetchall()


def first_gap(db: sqlite3.Connection, story: str, object_id: str) -> sqlite3.Row | None:
    for row in _gaps(db, story):
        if row["object_id"] == object_id:
            found: sqlite3.Row | None = db.execute(
                "SELECT name AS language,? AS purpose,? AS has_audio FROM language WHERE id=?",
                (row["purpose"], row["has_audio"], row["language_id"]),
            ).fetchone()
            return found
    return None


def incomplete_objects(
    db: sqlite3.Connection, story: str, language_id: str | None = None
) -> set[str]:
    return {row["object_id"] for row in _gaps(db, story, language_id)}


def published_files(db: sqlite3.Connection, story: str | None) -> list[sqlite3.Row]:
    return db.execute(
        REQUIREMENTS + """
        SELECT o.id AS object_id,l.name AS language,r.purpose,c.audio_digest,c.transcript_digest
        FROM requirements r
        JOIN language l ON l.story_id=r.story_id AND l.published=1 AND l.removed_ms IS NULL
          AND (r.one_language IS NULL OR l.id=r.one_language)
        JOIN object o ON o.id=r.id
        LEFT JOIN content_revision c ON c.object_id=r.id AND c.language_id=l.id
          AND c.purpose=r.purpose AND c.current=1
        WHERE r.story_id=? ORDER BY o.position,l.name,r.purpose
        """, (story,),
    ).fetchall()


def available_asset(path: Path, digest: str | None) -> bool:
    if digest is None:
        return False
    try:
        return asset_path(path, digest).is_file()
    except (ValueError, OSError):
        return False


def missing_object_ids(db: sqlite3.Connection, story: str) -> set[str]:
    return {row["object_id"] for row in _gaps(db, story, published_only=False)}


def draft_whisper_gaps(db: sqlite3.Connection, story: str) -> set[str]:
    return {
        row["object_id"] for row in _gaps(db, story, published_only=False)
        if not row["published"] and row["purpose"] == "whisper"
    }


def missing_by_language(db: sqlite3.Connection, story: str) -> dict[str, list[tuple[str, str]]]:
    grouped: dict[str, list[tuple[str, str]]] = {}
    for row in _gaps(db, story, published_only=False):
        grouped.setdefault(row["language_id"], []).append(
            (row["object_name"], row["purpose"])
        )
    return grouped


def gaps(db: sqlite3.Connection, story: str) -> dict[str, list[sqlite3.Row]]:
    grouped: dict[str, list[sqlite3.Row]] = {}
    for row in _gaps(db, story, published_only=False):
        grouped.setdefault(row["language_id"], []).append(row)
    return grouped


def withdraw_published_language(
    db: sqlite3.Connection, story_id: str, language_id: str, fallback: str
) -> int:
    changed = db.execute(
        "UPDATE language SET published=0 WHERE id=? AND story_id=? AND published=1",
        (language_id, story_id),
    ).rowcount
    if not changed:
        return 0
    epoch = advance_eligibility(db)
    visits = db.execute(
        "UPDATE active_visit SET language_id=?,eligibility_epoch=? WHERE language_id=?",
        (fallback, epoch, language_id),
    ).rowcount
    db.execute("UPDATE installation SET content_epoch=content_epoch+1 WHERE id=1")
    return visits


class Exhibit:
    def __init__(self, db: sqlite3.Connection, clock_recovery: bool = False) -> None:
        self.db = db
        self.clock_recovery = clock_recovery

    def admitting(self) -> bool:
        return bool(installation(self.db)["is_open"]) and not self.clock_recovery

    def can_set_clock(self) -> bool:
        return self.clock_recovery or not bool(installation(self.db)["is_open"])

    def confirm_clock(self, certificates_valid: bool, wall_ms: int) -> None:
        if not certificates_valid:
            raise ValueError("Certificates still need repair")
        with mutation(self.db):
            mark_confirmed(self.db, wall_ms)
        self.clock_recovery = False

    def require_running(self) -> None:
        if self.clock_recovery:
            raise ValueError("The exhibit is paused for clock recovery")

    def open(
        self, operation: str, now: Moment, *, intent: object = None, anyway: bool = False,
        account: str | None = None,
    ) -> str:
        with mutation(self.db):
            result = previous_operation(self.db, operation, "open", intent)
            if result is not None:
                return result
            self.require_running()
            current = installation(self.db)
            story = current["story_id"]
            if current["is_open"] or story is None or not ready_to_open(self.db, story):
                raise ValueError("The story is not ready to open")
            session = str(uuid4())
            self.db.execute(
                "INSERT INTO exhibit_session(id,story_id,opened_ms) VALUES (?,?,?)",
                (session, story, now.wall_ms),
            )
            self.db.execute(
                "UPDATE story SET live_since_ms=coalesce(live_since_ms,?) WHERE id=?",
                (now.wall_ms, story),
            )
            self.db.execute("UPDATE installation SET is_open=1,gate_rev=gate_rev+1 WHERE id=1")
            record(self.db, str(uuid4()), "open", story, now, now, current["timezone"])
            activity = "exhibit_opened_anyway" if anyway else "exhibit_opened"
            log_activity(self.db, now.wall_ms, activity, actor_id=account)
            remember_operation(self.db, operation, "open", intent, session, now)
            return session

    def close(
        self, operation: str, seen_or_returned: frozenset[str], now: Moment,
        *, intent: object = None, account: str | None = None,
    ) -> str:
        body = sorted(seen_or_returned) if intent is None else intent
        with mutation(self.db):
            result = previous_operation(self.db, operation, "close", body)
            if result is not None:
                return result
            self.require_running()
            current = installation(self.db)
            if not current["is_open"]:
                raise ValueError("The exhibit is already closed")
            out = self.db.execute("SELECT id FROM token WHERE state='out'").fetchall()
            returned = sum(token["id"] in seen_or_returned for token in out)
            for token in out:
                status = "desk" if token["id"] in seen_or_returned else "lost"
                release_token(self.db, token["id"], status, "close", now)
            self.db.execute(
                "UPDATE exhibit_session SET closed_ms=?,close_reason='close'"
                " WHERE close_reason IS NULL",
                (now.wall_ms,),
            )
            self.db.execute("UPDATE installation SET is_open=0,gate_rev=gate_rev+1 WHERE id=1")
            self.db.execute("DELETE FROM gallery_coverage")
            queue_close(self.db, now)
            record(
                self.db, str(uuid4()), "close", current["story_id"], now, now, current["timezone"]
            )
            log_activity(self.db, now.wall_ms, "exhibit_closed", {
                "lost": len(out) - returned, "checked_in": returned,
            }, actor_id=account)
            remember_operation(self.db, operation, "close", body, "closed", now)
            return "closed"

    def check_out(self, operation: str, token: str, language: str, now: Moment) -> str:
        body = (token, language)
        with mutation(self.db):
            result = previous_operation(self.db, operation, "checkout", body)
            if result is not None:
                return result
            self.require_running()
            journey = checkout(self.db, token, language, now)
            remember_operation(self.db, operation, "checkout", body, journey, now)
            return journey

    def release(self, operation: str, token: str, action: str, now: Moment) -> None:
        statuses = {"checkin": "desk", "lost": "lost", "retire": "retired"}
        if action not in statuses:
            raise ValueError("Unknown token action")
        with mutation(self.db):
            if previous_operation(self.db, operation, action, token) is not None:
                return
            self.require_running()
            release_token(self.db, token, statuses[action], action, now)
            remember_operation(self.db, operation, action, token, "released", now)

    def withdraw_language(self, language: str) -> None:
        with mutation(self.db):
            self.require_running()
            story = installation(self.db)["story_id"]
            main = self.db.execute(
                "SELECT main_language_id FROM story WHERE id=?", (story,)
            ).fetchone()
            if main is None or main[0] in (None, language):
                raise ValueError("The main language must remain published")
            withdraw_published_language(self.db, story, language, main[0])
