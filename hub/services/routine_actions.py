import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from hub.db.store import mutation
from hub.services import gallery_presence, routine_checks
from hub.services.diagnostics import signal_issue
from hub.services.exhibit import Exhibit, available_asset, published_files, ready_to_open
from hub.services.node_faults import FaultWords, fault_words
from hub.services.time import Moment
from hub.services.visits import installation, previous_operation


class ChangedOutcome(ValueError):
    pass


@dataclass(frozen=True)
class RequiredFile:
    language: str
    purpose: str
    audio: bool
    transcript: bool


@dataclass(frozen=True)
class ObjectReadiness:
    id: str
    name: str
    location: str
    state: str
    settings_ok: bool | None
    seen_ms: int | None
    files: list[RequiredFile]
    fault: FaultWords | None = None


@dataclass(frozen=True)
class Opening:
    complete: bool
    objects: list[ObjectReadiness]
    allowed: bool
    anyway: bool
    missing_languages: tuple[str, ...]
    main_language: str = ""


def opening(
    db: sqlite3.Connection, batch: sqlite3.Row | None, assets: Path | None,
) -> Opening:
    current = installation(db)
    story = current["story_id"]
    complete = batch is not None and batch["completed_ms"] is not None
    files: dict[str, list[RequiredFile]] = {}
    for row in published_files(db, story):
        audio, transcript = (row["audio_digest"], row["transcript_digest"])
        files.setdefault(row["object_id"], []).append(RequiredFile(
            row["language"], row["purpose"],
            audio is not None if assets is None else available_asset(assets, audio),
            transcript is not None if assets is None else available_asset(assets, transcript),
        ))
    objects = routine_checks.exhibit_objects(db, story)
    checks = {} if batch is None else {
        row["object_id"]: row for row in db.execute(
            "SELECT r.object_id,s.settings_epoch,c.state,c.scope,s.connection,s.seen_ms,s.fault"
            " FROM routine_object r LEFT JOIN object_check c ON c.id=r.check_id"
            " LEFT JOIN node_state s ON s.node_id=r.node_id AND s.hub_boot=?"
            " WHERE r.batch_id=?", (batch["boot"], batch["id"]),
        )
    }
    missing = tuple(sorted({
        item.language for group in files.values() for item in group
        if not item.audio or not item.transcript
    }))
    rows = []
    for row in objects:
        check = checks.get(row["id"])
        settings_ok = None
        seen_ms = None
        fault = None
        if row["node_id"] is not None and check is not None:
            seen_ms = check["seen_ms"]
            fault = fault_words(check["fault"], row["role"])
            if check["settings_epoch"] is not None:
                settings_ok = check["settings_epoch"] == current["settings_epoch"]
        rows.append(ObjectReadiness(
            row["id"], row["name"], row["location"],
            _object_state(row, check, complete, current["settings_epoch"], fault),
            settings_ok, seen_ms, files.get(row["id"], []), fault,
        ))
    anyway = any(row.state in ("Unassigned", "Not responding") for row in rows)
    main = db.execute(
        "SELECT l.name FROM story s JOIN language l ON l.id=s.main_language_id WHERE s.id=?",
        (story,),
    ).fetchone()
    return Opening(
        complete, rows, bool(complete and story and not missing and ready_to_open(db, story)),
        anyway, missing, main["name"] if main else "",
    )


def _object_state(
    obj: sqlite3.Row, check: sqlite3.Row | None, complete: bool, settings_epoch: int,
    fault: FaultWords | None = None,
) -> str:
    if obj["node_id"] is None:
        return "Unassigned"
    if check is not None and check["state"] == "ready" and check["scope"] == check["connection"]:
        if fault is not None:
            return "Not responding"
        return "Ready" if check["settings_epoch"] == settings_epoch else "Older settings"
    return "Not responding" if complete else "Checking"


@dataclass(frozen=True)
class Closing:
    complete: bool
    tokens: list[gallery_presence.Outstanding]
    could_not_check: tuple[str, ...]
    outcome: str


def closing(db: sqlite3.Connection, batch: sqlite3.Row, now: Moment) -> Closing:
    session = batch["exhibit_session"]
    tokens = gallery_presence.outstanding(db, session, now)
    unavailable = db.execute(
        "SELECT o.name FROM routine_object r JOIN object o ON o.id=r.object_id"
        " WHERE r.batch_id=? AND r.covered=0 ORDER BY o.position,o.id", (batch["id"],),
    ).fetchall()
    return Closing(
        batch["completed_ms"] is not None, tokens, tuple(row["name"] for row in unavailable),
        gallery_presence.outcome_key(session, tokens),
    )


HubTime = Callable[[sqlite3.Connection], Moment]


@dataclass(frozen=True)
class Confirmation:
    batch: str
    operation: str
    account: str
    staff_session: str
    outcome: str

    @property
    def receipt(self) -> tuple[str, str, str, str]:
        return (self.batch, self.account, self.staff_session, self.outcome)


def confirm_open(
    db: sqlite3.Connection, intent: Confirmation, assets: Path | None,
    sample: HubTime = routine_checks.hub_moment,
) -> str:
    with mutation(db):
        receipt = previous_operation(db, intent.operation, "open", intent.receipt)
        if receipt is not None:
            return receipt
        now = sample(db)
        batch = routine_checks.owned_batch(
            db, "open", intent.batch, intent.account, intent.staff_session, now,
        )
        view = opening(db, batch, assets)
        if not view.allowed or view.anyway != (intent.outcome == "anyway"):
            raise ChangedOutcome("Check the objects again before opening the exhibit.")
        session = Exhibit(db).open(
            intent.operation, now, intent=intent.receipt, anyway=view.anyway,
            account=intent.account,
        )
        for row in view.objects:
            for prefix, kind, level, status in (
                ("unassigned", "unassigned", "fix_now", "Unassigned"),
                ("silent", "not_responding", "fix_now", "Not responding"),
                ("settings", "old_settings", "check_today", "Older settings"),
            ):
                signal_issue(db, f"{prefix}/{row.id}", "object", kind, level, row.state == status,
                             now, row.id)
        return session


def confirm_close(
    db: sqlite3.Connection, intent: Confirmation, sample: HubTime = routine_checks.hub_moment,
) -> str:
    with mutation(db):
        receipt = previous_operation(db, intent.operation, "close", intent.receipt)
        if receipt is not None:
            return receipt
        now = sample(db)
        batch = routine_checks.owned_batch(
            db, "close", intent.batch, intent.account, intent.staff_session, now,
        )
        preview = closing(db, batch, now)
        if not preview.complete:
            raise routine_checks.InterruptedCheck("The gallery check didn’t finish.")
        if preview.outcome != intent.outcome:
            raise ChangedOutcome("The list changed while this was open.")
        seen = frozenset(
            token.token_id for token in preview.tokens if token.object_name is not None
        )
        return Exhibit(db).close(intent.operation, seen, now, intent=intent.receipt,
                                 account=intent.account)
