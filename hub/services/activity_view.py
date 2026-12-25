import csv
import io
import json
import sqlite3
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from hub.services import system_settings
from hub.services.device_logs import cell
from hub.services.visits import installation

KEPT_DAYS = 365
PRESETS = {1: "Today", 3: "Last 3 days", 7: "Last 7 days", 30: "Last 30 days",
           365: "Last 12 months"}
CATEGORIES = ("All", "Logins", "Accounts", "Exhibit", "Story", "Tokens", "Settings", "Hub",
              "Downloads")
WORDS = {
    "login": (1, "Signed in."),
    "login_failed": (1, "A sign-in attempt failed."),
    "login_failed_unknown": (1, "A sign-in attempt failed with an unknown username."),
    "account_added": (2, "Added a staff account."),
    "account_edited": (2, "Edited a staff account."),
    "account_deactivated": (2, "Deactivated a staff account."),
    "account_restored": (2, "Restored a staff account."),
    "password_reset": (2, "Reset a staff password."),
    "password_changed": (2, "Changed a staff password."),
    "role_changed": (2, "Changed a staff account’s role."),
    "username_regenerated": (2, "Changed a staff username."),
    "exhibit_opened": (3, "Opened the exhibit."),
    "exhibit_opened_anyway": (3, "Opened the exhibit anyway."),
    "exhibit_closed": (3, "Closed the exhibit."),
    "story_created": (4, "Created a story."),
    "story_renamed": (4, "Renamed the story."),
    "story_reordered": (4, "Changed the story order."),
    "story_retired": (4, "Retired the story."),
    "object_added": (4, "Added an object."),
    "object_edited": (4, "Edited an object."),
    "object_removed": (4, "Removed an object."),
    "completion_rule_changed": (4, "Changed the story’s completion rule."),
    "object_content_saved": (4, "Saved a recording or transcript."),
    "object_content_removed": (4, "Removed a recording or transcript."),
    "picture_saved": (4, "Saved a picture."),
    "picture_removed": (4, "Removed a picture."),
    "picture_description_changed": (4, "Changed a picture description."),
    "card_heading_changed": (4, "Changed a visitor card heading."),
    "card_template_changed": (4, "Changed the visitor card template."),
    "card_language_changed": (4, "Changed the visitor card language."),
    "card_wording_changed": (4, "Changed the visitor card wording."),
    "language_added": (4, "Added a language."),
    "language_removed": (4, "Removed a language."),
    "language_published": (4, "Published a language."),
    "language_unpublished": (4, "Unpublished a language."),
    "language_main_changed": (4, "Changed the main language."),
    "token_registered": (5, "Registered a token."),
    "token_marked_lost": (5, "Marked a token lost."),
    "token_retired": (5, "Retired a token."),
    "logo_saved": (6, "Saved the museum logo."),
    "logo_removed": (6, "Removed the museum logo."),
    "system_setting_changed": (6, "Changed a System setting."),
    "clock_confirmed": (7, "Confirmed the hub’s date and time."),
    "clock_changed": (7, "Changed the hub’s date and time."),
    "clock_recovered": (7, "Corrected the hub’s clock through recovery."),
    "certificates_repaired": (7, "Repaired the hub certificates."),
    "object_join_approved": (7, "Approved a waiting object."),
    "object_join_denied": (7, "Denied a waiting object."),
    "recovery_stick_written": (7, "Wrote the recovery stick."),
    "backup_restored": (7, "Restored a backup."),
    "software_updated": (7, "Updated the hub software."),
    "software_update_failed": (7, "The hub software update failed."),
    "backup_downloaded": (8, "Downloaded a backup."),
    "device_log_downloaded": (8, "Downloaded the device log."),
    "activity_downloaded": (8, "Downloaded the activity."),
    "support_bundle_downloaded": (8, "Downloaded the support bundle."),
    "report_downloaded": (8, "Downloaded a report."),
    "story_report_downloaded": (8, "Downloaded an earlier story report."),
}
FIELDS = ("When", "Who", "What happened")
SORTS = {"when": "occurred_ms", "who": "actor", "what": "wording"}
PURPOSE_WORDS = {
    "whisper": "whisper",
    "prompt": "prompt",
    "conclusion": "conclusion",
    "general": "general prompt",
}
DEFAULT_SETTING_WORDS = {
    "distances": "default listening distances",
    "volume": "default volume",
    "light": "default Light shows playback",
}
CARD_TEMPLATE_WORDS = {"A": "Side by side", "B": "Logo on top", "C": "Upright"}
ROLE_WORDS = {"administrator": "Administrator", "staff": "Staff"}


class Lookup:
    def __init__(self, db: sqlite3.Connection) -> None:
        self.db = db
        self.cache: dict[tuple[str, str], str] = {}

    def name(self, table: str, identifier: object, fallback: str) -> str:
        if not isinstance(identifier, str) or not identifier:
            return fallback
        key = (table, identifier)
        if key not in self.cache:
            column = "full_name" if table == "staff_account" else "name"
            row = self.db.execute(
                f"SELECT {column} FROM {table} WHERE id=?", (identifier,),
            ).fetchone()
            self.cache[key] = str(row[column]) if row is not None else ""
        return self.cache[key] or fallback

    def account(self, identifier: object) -> str:
        return self.name("staff_account", identifier, "a staff account")

    def object_name(self, identifier: object) -> str:
        return self.name("object", identifier, "an object")

    def language(self, identifier: object, provided: object = None) -> str:
        if isinstance(provided, str) and provided:
            return provided
        current = self.name("language", identifier, "")
        if current or not isinstance(identifier, str):
            return current or "a language"
        removed = self.db.execute(
            "SELECT json_extract(details,'$.name') FROM activity_log"
            " WHERE kind='language_removed' AND json_extract(details,'$.language')=?"
            " ORDER BY occurred_ms DESC LIMIT 1",
            (identifier,),
        ).fetchone()
        return str(removed[0]) if removed and removed[0] else "a language"

    def story(self, identifier: object) -> str:
        return self.name("story", identifier, "the story")


def _details(raw: object) -> dict[str, object]:
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(str(raw or "{}"))
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _text(details: dict[str, object], key: str, default: str = "") -> str:
    value = details.get(key, default)
    return value if isinstance(value, str) else default


def _distance_label(value: object) -> str:
    if not isinstance(value, dict):
        return ""
    try:
        return (
            f"Notice {int(str(value['notice_mm'])) / 1000:g} m · "
            f"Lean in {int(str(value['lean_mm'])) / 1000:g} m · "
            f"Listen {int(str(value['listen_mm'])) / 10:g} cm"
        )
    except (KeyError, TypeError, ValueError):
        return ""


def _moment(value: object, zone: ZoneInfo) -> str:
    try:
        stamp = int(str(value))
    except (TypeError, ValueError):
        return ""
    moment = datetime.fromtimestamp(stamp / 1000, zone)
    hour = moment.hour % 12 or 12
    return (
        f"{moment:%B} {moment.day}, {moment.year}, "
        f"{hour}:{moment:%M} {moment:%p}".lower()
    )


def _single(value: object, field: str) -> object:
    if isinstance(value, dict) and set(value) == {field}:
        return value[field]
    return value


def _setting_sentence(details: dict[str, object]) -> str:
    field = _text(details, "setting")
    old = _single(details.get("from"), field)
    new = _single(details.get("to"), field)
    if field == "wifi_name":
        if not old:
            return f"Set the Wi-Fi network name to {new}."
        return f"Changed the Wi-Fi network name from {old} to {new}."
    if field == "paper":
        if not old:
            return f"Set the paper size to {new}."
        return f"Changed the paper size from {old} to {new}."
    if field == "distances":
        return (
            f"Changed the {DEFAULT_SETTING_WORDS[field]} from {_distance_label(old)}"
            f" to {_distance_label(new)}."
        )
    if field == "volume":
        return f"Changed the default volume from {old}% to {new}%."
    if field == "light":
        return (
            f"Changed the {DEFAULT_SETTING_WORDS[field]} from"
            f" {'On' if old else 'Off'} to {'On' if new else 'Off'}."
        )
    return "Changed a System setting."


def sentence(
    db: sqlite3.Connection, kind: str, raw_details: object, zone: ZoneInfo,
    names: Lookup,
) -> str:
    details = _details(raw_details)
    if kind == "login":
        return "Signed in."
    if kind == "login_failed":
        return f"A sign-in attempt failed for {names.account(details.get('account'))}."
    if kind == "login_failed_unknown":
        return "A sign-in attempt failed with an unknown username."
    if kind == "account_added":
        return f"Added a staff account for {names.account(details.get('account'))}."
    if kind == "account_edited":
        return f"Edited {names.account(details.get('account'))}’s account."
    if kind == "account_deactivated":
        return f"Deactivated {names.account(details.get('account'))}’s account."
    if kind == "account_restored":
        return f"Restored {names.account(details.get('account'))}’s account."
    if kind == "password_reset":
        return f"Reset the password for {names.account(details.get('account'))}."
    if kind == "password_changed":
        return f"Changed {names.account(details.get('account'))}’s password."
    if kind == "role_changed":
        old = ROLE_WORDS.get(_text(details, "old"), _text(details, "old"))
        new = ROLE_WORDS.get(_text(details, "new"), _text(details, "new"))
        if old and new:
            return (
                f"Changed {names.account(details.get('account'))}’s role from {old} to {new}."
            )
        return f"Changed {names.account(details.get('account'))}’s role."
    if kind == "username_regenerated":
        if _text(details, "old") and _text(details, "new"):
            return (
                f"Changed {names.account(details.get('account'))}’s username from"
                f" {_text(details, 'old')} to {_text(details, 'new')}."
            )
        return f"Changed {names.account(details.get('account'))}’s username."
    if kind == "exhibit_opened":
        return "Opened the exhibit."
    if kind == "exhibit_opened_anyway":
        return "Opened the exhibit anyway."
    if kind == "exhibit_closed":
        return "Closed the exhibit."
    if kind == "story_created":
        return f"Created the story {_text(details, 'name') or names.story(details.get('story'))}."
    if kind == "story_renamed":
        if _text(details, "old") and _text(details, "new"):
            return f"Renamed the story from {_text(details, 'old')} to {_text(details, 'new')}."
        return f"Renamed the story {names.story(details.get('story'))}."
    if kind == "story_reordered":
        return f"Changed the order of {names.story(details.get('story'))}."
    if kind == "story_retired":
        return f"Retired the story {_text(details, 'name') or names.story(details.get('story'))}."
    if kind == "object_added":
        return f"Added the object {names.object_name(details.get('object'))}."
    if kind == "object_edited":
        return f"Edited the object {names.object_name(details.get('object'))}."
    if kind == "object_removed":
        return f"Removed the object {names.object_name(details.get('object'))}."
    if kind == "completion_rule_changed":
        return f"Changed the completion rule for {names.story(details.get('story'))}."
    if kind == "object_content_saved":
        object_name = names.object_name(details.get("object"))
        language = names.language(details.get("language"))
        purpose = PURPOSE_WORDS.get(_text(details, "purpose"), "content")
        kind_name = _text(details, "kind")
        suffix = " transcript" if kind_name == "transcript" else ""
        return f"Saved the {language} {purpose}{suffix} for {object_name}."
    if kind == "object_content_removed":
        object_name = names.object_name(details.get("object"))
        language = names.language(details.get("language"))
        purpose = PURPOSE_WORDS.get(_text(details, "purpose"), "content")
        kind_name = _text(details, "kind")
        suffix = " transcript" if kind_name == "transcript" else ""
        return f"Removed the {language} {purpose}{suffix} for {object_name}."
    if kind == "picture_saved":
        return f"Saved the picture for {names.object_name(details.get('object'))}."
    if kind == "picture_removed":
        return f"Removed the picture for {names.object_name(details.get('object'))}."
    if kind == "picture_description_changed":
        return f"Changed the picture description for {names.object_name(details.get('object'))}."
    if kind == "card_heading_changed":
        return f"Changed the visitor card heading for {names.object_name(details.get('object'))}."
    if kind == "card_template_changed":
        old = CARD_TEMPLATE_WORDS.get(_text(details, "old"), "")
        new = CARD_TEMPLATE_WORDS.get(_text(details, "new"), "")
        if old and new:
            return f"Changed the visitor card template from {old} to {new}."
        return WORDS[kind][1]
    if kind == "card_language_changed":
        return (
            f"Changed the visitor card language from {names.language(details.get('old'))}"
            f" to {names.language(details.get('new'))}."
        )
    if kind == "card_wording_changed":
        return f"Changed the visitor card wording for {names.language(details.get('language'))}."
    if kind == "language_added":
        return f"Added {names.language(details.get('language'))} as a draft."
    if kind == "language_published":
        return f"Published {names.language(details.get('language'))}."
    if kind == "language_unpublished":
        return f"Unpublished {names.language(details.get('language'))}."
    if kind == "language_main_changed":
        return f"Made {names.language(details.get('language'))} the main language."
    if kind == "language_removed":
        return f"Removed {names.language(details.get('language'), details.get('name'))}."
    if kind == "token_registered":
        return f"Registered Token {_text(details, 'number')}."
    if kind == "token_checked_out":
        return f"Checked out Token {_text(details, 'number')}."
    if kind == "token_checked_in":
        return f"Checked in Token {_text(details, 'number')}."
    if kind == "token_marked_lost":
        return f"Marked Token {_text(details, 'number')} lost."
    if kind == "token_retired":
        return f"Retired Token {_text(details, 'number')}."
    if kind == "logo_saved":
        return "Saved the museum logo."
    if kind == "logo_removed":
        return "Removed the museum logo."
    if kind == "system_setting_changed":
        return _setting_sentence(details)
    if kind == "clock_confirmed":
        return "Confirmed the hub’s date and time."
    if kind == "clock_changed":
        old_time = _moment(details.get("old_time_ms"), zone)
        new_time = _moment(details.get("new_time_ms"), zone)
        old_zone = _text(details, "old_zone")
        new_zone = _text(details, "new_zone")
        if old_time and new_time:
            zone_text = ""
            if old_zone != new_zone:
                zone_text = (
                    f" ({system_settings.time_zone_label(old_zone)}"
                    f" to {system_settings.time_zone_label(new_zone)})"
                )
            return f"Changed the hub’s date and time from {old_time} to {new_time}{zone_text}."
        return "Changed the hub’s date and time."
    if kind == "clock_recovered":
        return "Corrected the hub’s clock through recovery."
    if kind == "certificates_repaired":
        return "Repaired the hub certificates."
    if kind == "object_join_approved":
        return f"Approved {_text(details, 'hostname')} to join the hub."
    if kind == "object_join_denied":
        return f"Denied {_text(details, 'hostname')}’s request to join the hub."
    if kind == "recovery_stick_written":
        return "Wrote the recovery stick."
    if kind == "backup_restored":
        return "Restored a backup."
    if kind == "software_updated":
        return f"Updated the hub software to version {_text(details, 'version')}."
    if kind == "software_update_failed":
        return f"The hub software update to version {_text(details, 'version')} failed."
    if kind == "backup_downloaded":
        return "Downloaded a backup."
    if kind == "device_log_downloaded":
        first = _text(details, "from")
        last = _text(details, "to")
        return f"Downloaded the device log for {first} to {last}." if first and last else (
            "Downloaded the device log."
        )
    if kind == "activity_downloaded":
        first = _text(details, "from")
        last = _text(details, "to")
        return f"Downloaded the activity for {first} to {last}." if first and last else (
            "Downloaded the activity."
        )
    if kind == "support_bundle_downloaded":
        return "Downloaded the support bundle."
    if kind == "report_downloaded":
        filename = _text(details, "filename")
        return f"Downloaded {filename}." if filename else "Downloaded a report."
    if kind == "story_report_downloaded":
        story = names.name("earlier_story", details.get("story"), "an earlier story")
        return f"Downloaded the earlier story report for {story}."
    return WORDS.get(kind, (7, "Recorded a dashboard action."))[1]


def _actor(row: sqlite3.Row, details: dict[str, object]) -> str:
    if row["kind"] == "login_failed_unknown":
        return "Unknown username"
    if row["kind"] in ("token_checked_out", "token_checked_in"):
        return "Not recorded"
    if row["full_name"]:
        return str(row["full_name"])
    actor_name = _text(details, "actor_name")
    return actor_name or "Hub"


@dataclass(frozen=True, kw_only=True)
class Selection:
    zone: ZoneInfo
    today: date
    oldest: date
    first: date
    last: date
    preset: int | None
    category: str
    find: str
    order: str
    direction: str
    counts: dict[str, int]
    entries: list[dict[str, Any]]


@dataclass(frozen=True, kw_only=True)
class Export:
    content: bytes
    first: date
    last: date


def select(db: sqlite3.Connection, now_ms: int, args: dict[str, str]) -> Selection:
    zone = ZoneInfo(installation(db)["timezone"])
    today = datetime.fromtimestamp(now_ms / 1000, zone).date()
    oldest = today - timedelta(days=KEPT_DAYS - 1)
    raw_days = args.get("days")
    if raw_days in ("None", "none"):
        raw_days = None
    custom = "from" in args or "to" in args
    try:
        if raw_days not in (None, ""):
            preset = int(raw_days)
            if preset not in PRESETS:
                raise ValueError
            last = today
            first = today - timedelta(days=preset - 1)
        elif custom:
            preset = None
            first = date.fromisoformat(args.get("from", ""))
            last = date.fromisoformat(args.get("to", ""))
        else:
            preset = 7
            last = today
            first = today - timedelta(days=6)
        if not oldest <= first <= last <= today:
            raise ValueError
    except (ValueError, OverflowError):
        raise ValueError("Choose dates within the last year.") from None
    category = args.get("category", "All")
    if category not in CATEGORIES:
        category = "All"
    query = args.get("find", "").strip()[:160]
    first_ms = int(datetime.combine(first, time.min, zone).timestamp() * 1000)
    end_ms = int(datetime.combine(last + timedelta(days=1), time.min, zone).timestamp() * 1000)
    names = Lookup(db)
    records = db.execute(
        """
        SELECT log.id,log.occurred_ms,log.kind,log.details,
               actor.full_name
        FROM activity_log log
        LEFT JOIN staff_account actor ON actor.id=log.actor_id
        WHERE log.occurred_ms>=? AND log.occurred_ms<?
          AND log.kind NOT IN ('token_checked_in','token_checked_out')
        ORDER BY log.occurred_ms DESC,log.id DESC
        """,
        (first_ms, end_ms),
    ).fetchall()
    visible: list[dict[str, Any]] = []
    needle = query.casefold()
    for row in records:
        details = _details(row["details"])
        actor = _actor(row, details)
        wording = sentence(db, str(row["kind"]), row["details"], zone, names)
        group = WORDS.get(str(row["kind"]), (7, ""))[0]
        entry = {
            "id": row["id"], "occurred_ms": row["occurred_ms"],
            "actor": actor, "category": CATEGORIES[group], "wording": wording,
        }
        if not needle or needle in actor.casefold() or needle in wording.casefold():
            visible.append(entry)
    counts: Counter[str] = Counter(entry["category"] for entry in visible)
    counts["All"] = sum(counts.values())
    order = args.get("sort", "when")
    sort = SORTS.get(order, "occurred_ms")
    reverse = args.get("direction") != "asc"
    field = "occurred_ms" if sort == "occurred_ms" else sort
    matching = [
        entry for entry in visible if category == "All" or entry["category"] == category
    ]
    if field == "occurred_ms":
        matching.sort(key=lambda entry: (entry["occurred_ms"], entry["id"]), reverse=reverse)
    else:
        matching.sort(
            key=lambda entry: (str(entry[field]).casefold(), entry["id"]), reverse=reverse,
        )
    return Selection(
        zone=zone, today=today, oldest=oldest, first=first, last=last, preset=preset,
        category=category, find=query, order=order,
        direction="desc" if reverse else "asc", counts=dict(counts), entries=matching,
    )


def page(
    db: sqlite3.Connection, now_ms: int, args: dict[str, str],
) -> dict[str, Any]:
    chosen = select(db, now_ms, args)
    total = len(chosen.entries)
    try:
        requested = int(args.get("page", "1"))
    except ValueError:
        requested = 1
    current = min(max(1, requested), max(1, (total + 9) // 10))
    return {
        "categories": CATEGORIES, "category": chosen.category, "counts": chosen.counts,
        "presets": PRESETS, "preset": chosen.preset, "first": chosen.first,
        "last": chosen.last, "oldest": chosen.oldest, "today": chosen.today,
        "order": chosen.order, "direction": chosen.direction, "find": chosen.find,
        "page": current, "total": total,
        "rows": [
            {**entry, "when": _when(entry, chosen.zone)}
            for entry in chosen.entries[(current - 1) * 10:current * 10]
        ],
    }


def export(db: sqlite3.Connection, now_ms: int, args: dict[str, str]) -> Export:
    chosen = select(db, now_ms, args)
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(FIELDS)
    for entry in chosen.entries:
        writer.writerow((
            _when(entry, chosen.zone).isoformat(timespec="seconds"),
            cell(entry["actor"]), cell(entry["wording"]),
        ))
    return Export(
        content=stream.getvalue().encode("utf-8-sig"), first=chosen.first, last=chosen.last,
    )


@dataclass(frozen=True)
class Entry:
    occurred_ms: int
    actor: str
    kind: str
    wording: str
    details: str


def entries(db: sqlite3.Connection, start_ms: int) -> Iterator[Entry]:
    zone = ZoneInfo(installation(db)["timezone"])
    names = Lookup(db)
    for row in db.execute(
        "SELECT log.occurred_ms,log.kind,log.details,actor.full_name FROM activity_log log"
        " LEFT JOIN staff_account actor ON actor.id=log.actor_id"
        " WHERE log.occurred_ms>=? ORDER BY log.occurred_ms,log.id", (start_ms,),
    ):
        yield Entry(
            row["occurred_ms"], _actor(row, _details(row["details"])), row["kind"],
            sentence(db, row["kind"], row["details"], zone, names), row["details"],
        )


def _when(entry: dict[str, Any], zone: ZoneInfo) -> datetime:
    return datetime.fromtimestamp(entry["occurred_ms"] / 1000, zone)
