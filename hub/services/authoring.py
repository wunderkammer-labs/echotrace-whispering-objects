import math
import sqlite3
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from hub.db.store import mutation
from hub.services import content, diagnostics, staging
from hub.services.activity import log_activity
from hub.services.public_links import new_public_id
from hub.services.settings import OBJECT_VOLUME_START
from hub.services.time import Moment
from hub.services.visits import installation, previous_operation, remember_operation

ROLES = ("whisper", "mystery")
COMPLETION_MODES = ("every", "count", "set")
MYSTERY_EXISTS = "The story already has its Mystery Object."

Behavior = tuple[int | None, int | None, int | None, int | None, int | None]
CompletionRule = tuple[str, int | None, tuple[str, ...]]


@dataclass(frozen=True, kw_only=True)
class ObjectDraft:
    name: str
    role: str = ""
    location: str = ""
    catalogue_number: str | None = None
    behavior_form: dict[str, str] | None = None
    node_id: str | None = None
    completion: CompletionRule | None = None
    volume: int | None = None


class AuthoringError(ValueError):
    pass


class FieldError(AuthoringError):
    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field


class CompletionError(ValueError):
    def __init__(self, message: str, field: str) -> None:
        super().__init__(message)
        self.field = field


def _clean(value: str | None) -> str | None:
    return value.strip() if value and value.strip() else None


def create_object(
    db: sqlite3.Connection,
    draft: ObjectDraft,
    *,
    operation: str,
    attachments: tuple[object, ...] = (),
    install_attachments: Callable[[str], None] | None = None,
    actor_id: str | None = None,
    now: Moment,
) -> str:
    body: tuple[object, ...] = (
        draft.role,
        draft.name.strip(),
        _clean(draft.location),
        _clean(draft.catalogue_number),
        tuple(draft.behavior_form.values()) if draft.behavior_form else None,
        _clean(draft.node_id) or "",
        draft.completion,
        draft.volume,
    )
    if attachments:
        body += attachments
    try:
        remembered = previous_operation(db, operation, "object_create", body)
    except ValueError as error:
        raise AuthoringError("This add form was already saved with different details.") from error
    if remembered is not None:
        return remembered
    if draft.role not in ROLES:
        raise AuthoringError("Choose a role.")
    cleaned_name = draft.name.strip()
    if not cleaned_name:
        raise AuthoringError("Give this object a name so staff can find it.")
    defaults = db.execute("SELECT * FROM object_defaults WHERE id=1").fetchone()
    behavior = _behavior_from_form(defaults, draft.behavior_form) if draft.behavior_form else None
    node = _checked_node(db, _clean(draft.node_id) or "", None, draft.role)
    story_id = installation(db)["story_id"]
    if not story_id:
        raise AuthoringError("There is no story to add an object to yet.")
    if draft.role == "mystery":
        held = db.execute(
            "SELECT 1 FROM object WHERE story_id=? AND role='mystery' AND removed_ms IS NULL",
            (story_id,),
        ).fetchone()
        if held is not None:
            raise AuthoringError(MYSTERY_EXISTS)
    object_id = str(uuid4())
    position = db.execute(
        "SELECT COALESCE(MAX(position) + 1, 0) FROM object"
        " WHERE story_id=? AND removed_ms IS NULL",
        (story_id,),
    ).fetchone()[0]
    try:
        db.execute(
            "INSERT INTO object (id, story_id, public_id, role, name, location,"
            " catalogue_number, position, added_ms, revision) VALUES (?,?,?,?,?,?,?,?,?,0)",
            (
                object_id,
                story_id,
                new_public_id(db, cleaned_name),
                draft.role,
                cleaned_name,
                _clean(draft.location) or "",
                _clean(draft.catalogue_number),
                position,
                now.wall_ms,
            ),
        )
    except sqlite3.IntegrityError:
        if draft.role == "mystery":
            raise AuthoringError(MYSTERY_EXISTS) from None
        raise
    if behavior is not None or node or draft.volume is not None:
        override = behavior or (None, None, None, None, None)
        if draft.volume is not None:
            override = (override[0], override[1], override[2], draft.volume, override[4])
        _write_behavior(db, object_id, override, node)
    if draft.completion is not None:
        save_completion(db, story_id, *draft.completion)
    if install_attachments is not None:
        install_attachments(object_id)
    log_activity(db, now.wall_ms, "object_added", {"object": object_id}, actor_id=actor_id)
    remember_operation(db, operation, "object_create", body, object_id, now)
    return object_id


def _number(
    form: Mapping[str, str], field: str, label: str, low: float, high: float | None,
) -> float:
    try:
        parsed = float(form[field])
    except (KeyError, ValueError):
        raise FieldError(field, f"Enter {label} as a number.") from None
    if not math.isfinite(parsed):
        raise FieldError(field, f"Enter {label} as a number.")
    if parsed < low:
        raise FieldError(field, f"{label} must be at least {low:g}.")
    if high is not None and parsed > high:
        message = (
            "Lean in can be up to 4 m: the distance sensor can’t see further."
            if field == "lean_m" else f"{label} must be between {low:g} and {high:g}."
        )
        raise FieldError(field, message)
    return parsed


def distances_from_form(form: Mapping[str, str]) -> tuple[int, int, int]:
    notice_mm = round(_number(form, "notice_m", "Notice", 1, 10) * 1000)
    lean_mm = round(_number(form, "lean_m", "Lean in", 0.3, 4) * 1000)
    listen_mm = round(_number(form, "listen_cm", "Listen", 10, None) * 10)
    if lean_mm >= notice_mm:
        raise FieldError("lean_m", "Lean in has to be closer than Notice.")
    if listen_mm >= lean_mm:
        raise FieldError("listen_cm", "Listen has to be closer than Lean in.")
    return notice_mm, lean_mm, listen_mm


def _behavior_from_form(defaults: sqlite3.Row, form: dict[str, str]) -> Behavior:
    notice_mm, lean_mm, listen_mm = distances_from_form(form)
    volume = checked_volume(form["volume"])
    if volume is None:
        raise FieldError("volume", "Enter volume as a number.")
    light_on = form["light"] == "on"
    distances = (notice_mm, lean_mm, listen_mm) != (
        defaults["notice_mm"],
        defaults["lean_mm"],
        defaults["listen_mm"],
    )
    default_volume = (
        defaults["volume"] if defaults["volume"] is not None else OBJECT_VOLUME_START
    )
    return (
        notice_mm if distances else None,
        lean_mm if distances else None,
        listen_mm if distances else None,
        volume if volume != default_volume else None,
        (1 if light_on else 0) if light_on != bool(defaults["light"]) else None,
    )


def _whisper_rows(db: sqlite3.Connection, story_id: str | None) -> list[sqlite3.Row]:
    if not story_id:
        return []
    return db.execute(
        "SELECT id, name FROM object WHERE story_id=? AND role='whisper'"
        " AND removed_ms IS NULL ORDER BY position",
        (story_id,),
    ).fetchall()


def _rule(db: sqlite3.Connection, story_id: str) -> tuple[str, int | None, frozenset[str]]:
    story = db.execute(
        "SELECT completion_mode, completion_count FROM story WHERE id=?", (story_id,)
    ).fetchone()
    chosen = frozenset(
        row[0]
        for row in db.execute(
            "SELECT object_id FROM required_object WHERE story_id=?", (story_id,)
        )
    )
    return (story["completion_mode"], story["completion_count"], chosen)


def completion_view(db: sqlite3.Connection, story_id: str) -> dict[str, object]:
    mode, count, chosen = _rule(db, story_id)
    return {
        "mode": mode,
        "count": count,
        "chosen": chosen,
        "whispers": [dict(row) for row in _whisper_rows(db, story_id)],
    }


def checked_completion(
    db: sqlite3.Connection, mode: str, raw_count: str, chosen: Iterable[str]
) -> CompletionRule:
    story_id = installation(db)["story_id"]
    whispers = [row["id"] for row in _whisper_rows(db, story_id)]
    mode = (mode or "").strip()
    if mode not in COMPLETION_MODES:
        raise CompletionError("Choose how the conclusion counts whispers.", "completion_mode")
    if mode == "count":
        if not whispers:
            raise CompletionError("This story has no whispering objects yet.", "completion_mode")
        try:
            value = int((raw_count or "").strip())
        except ValueError:
            value = 0
        if not 1 <= value <= len(whispers):
            raise CompletionError(f"Choose a number from 1 to {len(whispers)}.", "completion_count")
        return mode, value, ()
    if mode == "set":
        live = set(whispers)
        picked = tuple(dict.fromkeys(chosen))
        if any(value not in live for value in picked):
            raise CompletionError("The whisper list changed. Choose again.", "completion_whispers")
        if not picked:
            raise CompletionError("Choose at least one whisper.", "completion_whispers")
        return mode, None, picked
    return mode, None, ()


def save_completion(
    db: sqlite3.Connection, story_id: str, mode: str, count: int | None, chosen: tuple[str, ...]
) -> None:
    raw_count = "" if count is None else str(count)
    checked_completion(db, mode, raw_count, chosen)
    db.execute(
        "UPDATE story SET completion_mode=?, completion_count=? WHERE id=?",
        (mode, count, story_id),
    )
    db.execute("DELETE FROM required_object WHERE story_id=?", (story_id,))
    db.executemany(
        "INSERT INTO required_object (story_id, object_id) VALUES (?,?)",
        [(story_id, object_id) for object_id in chosen],
    )


def checked_volume(raw: str | None) -> int | None:
    if raw is None:
        return None
    text = raw.strip()
    if not text:
        return None
    try:
        value = int(text)
    except ValueError:
        raise FieldError("volume", "Enter volume as a number.") from None
    if not 0 <= value <= 100:
        raise FieldError("volume", "Volume must be between 0 and 100 per cent.")
    return value


def _snapshot(db: sqlite3.Connection, object_id: str) -> tuple[Behavior | None, str | None]:
    override = db.execute(
        "SELECT notice_mm, lean_mm, listen_mm, volume, light"
        " FROM object_override WHERE object_id=?",
        (object_id,),
    ).fetchone()
    node = db.execute(
        "SELECT node_id FROM object_node WHERE object_id=?", (object_id,)
    ).fetchone()
    return (tuple(override) if override else None, node["node_id"] if node else None)


def _checked_node(
    db: sqlite3.Connection, node: str, except_object_id: str | None, role: str
) -> str | None:
    if not node:
        return None
    known = db.execute(
        "SELECT 1 FROM node WHERE id=? AND revoked=0 AND role IN (?, 'combined')",
        (node, role),
    ).fetchone()
    if known is None:
        raise AuthoringError("Choose a node the hub can see.")
    held = db.execute(
        "SELECT 1 FROM object_node a JOIN object o ON o.id=a.object_id"
        " AND o.removed_ms IS NULL WHERE a.node_id=? AND a.object_id != ?",
        (node, except_object_id or ""),
    ).fetchone()
    if held is not None:
        raise AuthoringError("That node is already in use by another object.")
    return node


def _write_behavior(
    db: sqlite3.Connection, object_id: str, override: Behavior, node: str | None
) -> None:
    prior = db.execute(
        "SELECT notice_mm, lean_mm, listen_mm, volume, light"
        " FROM object_override WHERE object_id=?",
        (object_id,),
    ).fetchone()
    current = db.execute(
        "SELECT node_id FROM object_node WHERE object_id=?", (object_id,)
    ).fetchone()
    node_before = current["node_id"] if current else None
    if override == (None, None, None, None, None):
        db.execute("DELETE FROM object_override WHERE object_id=?", (object_id,))
    else:
        db.execute(
            "INSERT INTO object_override"
            " (object_id, notice_mm, lean_mm, listen_mm, volume, light)"
            " VALUES (?,?,?,?,?,?) ON CONFLICT(object_id) DO UPDATE SET"
            " notice_mm=excluded.notice_mm, lean_mm=excluded.lean_mm,"
            " listen_mm=excluded.listen_mm, volume=excluded.volume, light=excluded.light",
            (object_id, *override),
        )
    if node != node_before:
        db.execute("DELETE FROM object_node WHERE object_id=?", (object_id,))
        if node:
            db.execute(
                "INSERT INTO object_node (object_id, node_id) VALUES (?,?)", (object_id, node)
            )
    changed = override != (tuple(prior) if prior else (None, None, None, None, None))
    if changed or node != node_before:
        db.execute("UPDATE installation SET settings_epoch=settings_epoch+1 WHERE id=1")


def update_object(
    db: sqlite3.Connection,
    draft: ObjectDraft,
    *,
    object_id: str,
    revision: int,
    actor_id: str | None = None,
    now: Moment,
) -> int:
    cleaned_name = draft.name.strip()
    if not cleaned_name:
        raise AuthoringError("Give this object a name so staff can find it.")
    story_id = installation(db)["story_id"]
    row = db.execute(
        "SELECT story_id, role, removed_ms, revision, name, location, catalogue_number"
        " FROM object WHERE id=?",
        (object_id,),
    ).fetchone()
    if row is None or row["story_id"] != story_id or row["removed_ms"] is not None:
        raise AuthoringError("That record is no longer available.")
    if row["revision"] != revision:
        raise AuthoringError("This object changed after you opened it. Open it again to continue.")
    edited = (cleaned_name, _clean(draft.location) or "", _clean(draft.catalogue_number))
    stored = (row["name"], row["location"], row["catalogue_number"])
    override_before, node_before = _snapshot(db, object_id)
    override_before = override_before or (None, None, None, None, None)
    if draft.behavior_form is None:
        override_after = override_before
    else:
        override_after = _behavior_from_form(
            db.execute("SELECT * FROM object_defaults WHERE id=1").fetchone(), draft.behavior_form
        )
    if draft.volume is not None:
        override_after = (
            override_after[0],
            override_after[1],
            override_after[2],
            draft.volume,
            override_after[4],
        )
    if draft.node_id is None:
        node_after = node_before
    else:
        node_after = _checked_node(db, _clean(draft.node_id) or "", object_id, row["role"])
    rule_changed = False
    if draft.completion is not None:
        rule_changed = (
            draft.completion[0],
            draft.completion[1],
            frozenset(draft.completion[2]),
        ) != _rule(db, story_id)
    changed = (
        edited != stored
        or override_after != override_before
        or node_after != node_before
        or rule_changed
    )
    if not changed:
        return int(row["revision"])
    with mutation(db):
        db.execute(
            "UPDATE object SET name=?, location=?, catalogue_number=?, revision=revision+1"
            " WHERE id=?",
            (*edited, object_id),
        )
        _write_behavior(db, object_id, override_after, node_after)
        if draft.completion is not None and rule_changed:
            save_completion(db, story_id, *draft.completion)
        log_activity(db, now.wall_ms, "object_edited", {"object": object_id}, actor_id=actor_id)
    return int(row["revision"]) + 1


REMOVED_GONE = "That record is no longer available."
REMOVED_NOT_WHISPER = "Only a whispering object can be removed."
REMOVED_WHILE_OPEN = "Close the exhibit to remove an object."


def _removable_digests(db: sqlite3.Connection, object_id: str) -> list[str]:
    digests: list[str] = []
    picture = db.execute(
        "SELECT asset_digest, phone_digest FROM object_picture WHERE object_id=?",
        (object_id,),
    ).fetchone()
    if picture is not None:
        digests += [picture[key] for key in picture.keys() if picture[key]]
    return list(dict.fromkeys(digests))


def remaining_required(db: sqlite3.Connection, object_id: str) -> list[sqlite3.Row]:
    return db.execute(
        "SELECT o.id, o.name FROM required_object r JOIN object o ON o.id=r.object_id"
        " WHERE r.story_id=(SELECT story_id FROM object WHERE id=?) AND o.id<>?"
        " AND o.removed_ms IS NULL AND EXISTS"
        " (SELECT 1 FROM required_object WHERE object_id=?) ORDER BY o.position",
        (object_id, object_id, object_id),
    ).fetchall()


def remove_object(
    db: sqlite3.Connection,
    *,
    assets: Path,
    object_id: str,
    actor_id: str | None = None,
    confirmed_required: frozenset[str] = frozenset(),
    now: Moment,
) -> None:
    with mutation(db):
        if installation(db)["is_open"]:
            raise AuthoringError(REMOVED_WHILE_OPEN)
        story_id = installation(db)["story_id"]
        row = db.execute(
            "SELECT story_id, role, removed_ms FROM object WHERE id=?", (object_id,)
        ).fetchone()
        if row is None or row["story_id"] != story_id or row["removed_ms"] is not None:
            raise AuthoringError(REMOVED_GONE)
        if row["role"] != "whisper":
            raise AuthoringError(REMOVED_NOT_WHISPER)
        mode, count, chosen = _rule(db, story_id)
        if mode == "count" and count is not None:
            remaining = db.execute(
                "SELECT COUNT(*) FROM object"
                " WHERE story_id=? AND role='whisper' AND removed_ms IS NULL AND id<>?",
                (story_id, object_id),
            ).fetchone()[0]
            if remaining < count:
                raise AuthoringError(
                    f"The story needs {count} whispers and removing this object"
                    f" would leave {remaining}. Change the completion rule"
                    " before removing it."
                )
        if mode == "set" and object_id in chosen:
            remaining_ids = frozenset(row["id"] for row in remaining_required(db, object_id))
            if not remaining_ids:
                raise AuthoringError(
                    "This object is one of the whispers the conclusion requires."
                    " Change the completion rule before removing it."
                )
            if confirmed_required != remaining_ids:
                raise AuthoringError(
                    "Review the remaining required whispers before removing this object."
                )
            log_activity(
                db, now.wall_ms, "completion_rule_changed", {"story": story_id}, actor_id=actor_id
            )
        digests = _removable_digests(db, object_id)
        db.execute(
            "UPDATE object SET removed_ms=?, revision=revision+1 WHERE id=?",
            (now.wall_ms, object_id),
        )
        had_settings = db.execute(
            "SELECT 1 FROM object_override WHERE object_id=?"
            " UNION SELECT 1 FROM object_node WHERE object_id=?",
            (object_id, object_id),
        ).fetchone()
        db.execute("DELETE FROM object_node WHERE object_id=?", (object_id,))
        db.execute("DELETE FROM object_override WHERE object_id=?", (object_id,))
        db.execute("DELETE FROM required_object WHERE object_id=?", (object_id,))
        db.execute("DELETE FROM object_picture WHERE object_id=?", (object_id,))
        retired = db.execute(
            "UPDATE content_revision SET current=0 WHERE object_id=? AND current=1", (object_id,)
        )
        if retired.rowcount:
            db.execute("UPDATE installation SET content_epoch=content_epoch+1 WHERE id=1")
        if had_settings is not None:
            db.execute("UPDATE installation SET settings_epoch=settings_epoch+1 WHERE id=1")
        diagnostics.resolve_object_issues(db, object_id, now)
        log_activity(db, now.wall_ms, "object_removed", {"object": object_id}, actor_id=actor_id)
    for digest in digests:
        staging.release_asset(db, assets, digest)
    content.reclaim_revisions(db, assets)
