import sqlite3
from uuid import uuid4

from hub.db.store import mutation
from hub.services.activity import log_activity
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
        JOIN language l ON l.id=s.main_language_id AND l.published=1
        WHERE s.id=?
        """,
        (story,),
    ).fetchone()
    if found is None:
        return False
    missing = db.execute(
        """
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
        SELECT 1 FROM requirements r JOIN language l ON l.story_id=r.story_id AND l.published=1
          AND (r.one_language IS NULL OR l.id=r.one_language)
        LEFT JOIN content_revision c ON c.object_id=r.id AND c.language_id=l.id
          AND c.purpose=r.purpose AND c.current=1
        WHERE r.story_id=? AND (c.audio_digest IS NULL OR c.transcript_digest IS NULL) LIMIT 1
        """,
        (story,),
    ).fetchone()
    return missing is None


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

    def open(self, operation: str, now: Moment) -> str:
        with mutation(self.db):
            result = previous_operation(self.db, operation, "open", None)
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
            log_activity(self.db, now.wall_ms, "exhibit_opened")
            remember_operation(self.db, operation, "open", None, session, now)
            return session

    def close(self, operation: str, seen_or_returned: frozenset[str], now: Moment) -> str:
        body = sorted(seen_or_returned)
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
            queue_close(self.db, now)
            record(
                self.db, str(uuid4()), "close", current["story_id"], now, now, current["timezone"]
            )
            log_activity(self.db, now.wall_ms, "exhibit_closed", {"lost": len(out) - returned})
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
            changed = self.db.execute(
                "UPDATE language SET published=0 WHERE id=? AND story_id=? AND published=1",
                (language, story),
            ).rowcount
            if changed:
                epoch = advance_eligibility(self.db)
                self.db.execute(
                    "UPDATE active_visit SET language_id=?,eligibility_epoch=? WHERE language_id=?",
                    (main[0], epoch, language),
                )
                self.db.execute("UPDATE installation SET content_epoch=content_epoch+1 WHERE id=1")
