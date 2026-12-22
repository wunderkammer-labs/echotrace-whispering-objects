import json
import sqlite3
from dataclasses import dataclass
from hashlib import sha256

from hub.db.store import mutation
from hub.services.diagnostics import signal_issue
from hub.services.public_links import SHORT_LINK
from hub.services.time import Moment
from hub.services.visits import installation

HUB_ADDRESS = "echotrace.local"
HEADING_LIMIT = 28
DEFAULT_HEADINGS = {"whisper": "Read along on your phone", "mystery": "Place your token inside"}
PAGE_LINES = {
    "reading": "Stay near the object while you read.",
    "place": "Place your token in the Mystery Object",
}
PAGE_LINE_LIMIT = 80
REMINDER_KEY = "visitor_cards_to_print"
REMINDER_KIND = "visitor_cards_to_print"

SELECT = """
SELECT o.id, o.story_id, o.role, o.name, o.location, o.public_id,
       CASE WHEN p.language_id IS NULL OR lower(l.tag)='en' OR lower(l.tag) LIKE 'en-%'
            THEN c.heading ELSE h.heading END AS heading,
       c.printed_fingerprint, p.template, p.language_id,
       s.name AS story_name
FROM object o
LEFT JOIN card_state c ON c.object_id=o.id
LEFT JOIN card_preferences p ON p.story_id=o.story_id
LEFT JOIN language l ON l.id=p.language_id AND l.published=1
LEFT JOIN card_language_heading h ON h.object_id=o.id AND h.language_id=l.id
JOIN story s ON s.id=o.story_id
"""


@dataclass(frozen=True)
class PrintedValues:
    story_name: str
    object_name: str
    location: str
    heading: str
    template: str
    card_language: str
    logo_digest: str
    wifi_name: str
    link: str
    hub_address: str
    wifi_instructions: str


@dataclass(frozen=True)
class Card:
    object_id: str
    name: str
    location: str
    role: str
    public_id: str
    heading: str
    edited: bool
    to_print: bool
    link: str
    fingerprint: str
    default_heading: str
    language_tag: str
    direction: str
    wifi_instructions: str


def visitor_link(public_id: str, role: str) -> str:
    if SHORT_LINK.fullmatch(public_id):
        return f"http://{HUB_ADDRESS}/{public_id}"
    path = f"/visit/mystery/{public_id}" if role == "mystery" else f"/visit/{public_id}"
    return f"http://{HUB_ADDRESS}{path}"


def _fingerprint(values: PrintedValues) -> str:
    return _digest(vars(values))


def settings_version(template: str, language: str | None, copy: dict[str, str]) -> str:
    return _digest((template, language, copy))


def _digest(value: object) -> str:
    joined = json.dumps(value, sort_keys=True, separators=(",", ":"))
    return sha256(joined.encode()).hexdigest()


def language_copy(
    db: sqlite3.Connection, language_id: str | None
) -> tuple[str, str, dict[str, str]]:
    row = db.execute(
        "SELECT l.tag,l.direction,c.whisper_heading,c.mystery_heading,c.wifi_instructions,"
        "c.reading_line,c.place_token_line"
        " FROM language l LEFT JOIN card_language_copy c ON c.language_id=l.id"
        " WHERE l.id=? AND l.published=1", (language_id,),
    ).fetchone()
    if row is None or (row["tag"] or "").lower().split("-")[0] == "en":
        return "en", "ltr", {
            **DEFAULT_HEADINGS,
            "wifi": "Join the Wi-Fi {wifi}, then scan the code or go to",
            **PAGE_LINES,
        }
    return row["tag"] or "und", row["direction"], {
        "whisper": row["whisper_heading"] or "",
        "mystery": row["mystery_heading"] or "",
        "wifi": row["wifi_instructions"] or "",
        "reading": row["reading_line"] or "",
        "place": row["place_token_line"] or "",
    }


def page_lines(db: sqlite3.Connection, language_id: str | None) -> dict[str, str]:
    copy = language_copy(db, language_id)[2]
    return {key: copy[key] or english for key, english in PAGE_LINES.items()}


class CopyError(ValueError):
    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field


def save_language_copy(
    db: sqlite3.Connection, language_id: str, whisper_heading: str,
    mystery_heading: str, wifi_instructions: str, now: Moment,
    reading_line: str = "", place_token_line: str = "",
) -> None:
    for field, label, text in (
        ("whisper_heading", "The whisper card heading", whisper_heading),
        ("mystery_heading", "The Mystery Object card heading", mystery_heading),
    ):
        if not 1 <= len(text) <= HEADING_LIMIT:
            raise CopyError(field, f"{label} needs 1 to {HEADING_LIMIT} characters.")
    if len(wifi_instructions) > 300 or wifi_instructions.count("{wifi}") != 1:
        raise CopyError(
            "wifi_instructions",
            "Include {wifi} once in the Wi-Fi instructions. Use up to 300 characters.",
        )
    for field, text in (("reading_line", reading_line), ("place_token_line", place_token_line)):
        if len(text) > PAGE_LINE_LIMIT:
            raise CopyError(field, f"This line needs up to {PAGE_LINE_LIMIT} characters.")
    with mutation(db):
        valid = db.execute(
            "SELECT 1 FROM language WHERE id=? AND published=1 AND story_id=?",
            (language_id, installation(db)["story_id"]),
        ).fetchone()
        if valid is None:
            raise ValueError("Choose a published card language.")
        db.execute(
            "INSERT INTO card_language_copy VALUES (?,?,?,?,?,?) ON CONFLICT(language_id)"
            " DO UPDATE SET whisper_heading=excluded.whisper_heading,"
            " mystery_heading=excluded.mystery_heading,"
            " wifi_instructions=excluded.wifi_instructions,"
            " reading_line=excluded.reading_line,"
            " place_token_line=excluded.place_token_line",
            (language_id, whisper_heading, mystery_heading, wifi_instructions,
             reading_line or None, place_token_line or None),
        )
        sync_reminder(db, now)


def _rows(db: sqlite3.Connection, story_id: str) -> list[sqlite3.Row]:
    return db.execute(
        SELECT + " WHERE o.story_id=? AND o.removed_ms IS NULL ORDER BY o.position",
        (story_id,),
    ).fetchall()


def _rows_by_ids(db: sqlite3.Connection, object_ids: list[str]) -> list[sqlite3.Row]:
    marks = ",".join("?" for _ in object_ids)
    return db.execute(
        SELECT + f" WHERE o.id IN ({marks}) AND o.removed_ms IS NULL", object_ids
    ).fetchall()


def _printed_values(
    row: sqlite3.Row, hub: sqlite3.Row, copy: dict[str, str]
) -> PrintedValues:
    return PrintedValues(
        story_name=row["story_name"],
        object_name=row["name"],
        location=row["location"],
        heading=row["heading"] or copy[row["role"]],
        template=row["template"] or "A",
        card_language=row["language_id"] or "en",
        logo_digest=hub["logo_digest"] or "",
        wifi_name=hub["wifi_name"],
        link=visitor_link(row["public_id"], row["role"]),
        hub_address=HUB_ADDRESS,
        wifi_instructions=copy["wifi"],
    )


def _card(db: sqlite3.Connection, row: sqlite3.Row, hub: sqlite3.Row) -> Card:
    tag, direction, copy = language_copy(db, row["language_id"])
    values = _printed_values(row, hub, copy)
    return Card(
        object_id=row["id"],
        name=row["name"],
        location=row["location"],
        role=row["role"],
        public_id=row["public_id"],
        heading=values.heading,
        edited=row["heading"] is not None,
        to_print=row["printed_fingerprint"] != _fingerprint(values),
        link=values.link,
        fingerprint=_fingerprint(values),
        default_heading=copy[row["role"]],
        language_tag=tag,
        direction=direction,
        wifi_instructions=copy["wifi"],
    )


def cards(db: sqlite3.Connection, story_id: str) -> list[Card]:
    hub = installation(db)
    return [_card(db, row, hub) for row in _rows(db, story_id)]


def card(db: sqlite3.Connection, object_id: str) -> Card | None:
    row = db.execute(
        "SELECT story_id FROM object WHERE id=? AND removed_ms IS NULL", (object_id,)
    ).fetchone()
    if row is None:
        return None
    return next((c for c in cards(db, row["story_id"]) if c.object_id == object_id), None)


def matching(cards: list[Card], query: str) -> list[Card]:
    needle = query.strip().casefold()
    if not needle:
        return cards
    return [c for c in cards if needle in c.name.casefold() or needle in c.location.casefold()]


def save_heading(db: sqlite3.Connection, object_id: str, heading: str, now: Moment) -> None:
    if not heading.strip() or len(heading) > HEADING_LIMIT:
        raise ValueError("A card heading needs 1 to 28 characters.")
    _write_heading(db, object_id, heading, now)


def use_default_heading(db: sqlite3.Connection, object_id: str, now: Moment) -> None:
    _write_heading(db, object_id, None, now)


def _write_heading(
    db: sqlite3.Connection, object_id: str, heading: str | None, now: Moment
) -> None:
    with mutation(db):
        row = db.execute(SELECT + " WHERE o.id=? AND o.removed_ms IS NULL", (object_id,)).fetchone()
        if row is None:
            raise ValueError("That card is no longer available.")
        tag, _, copy = language_copy(db, row["language_id"])
        value = None if heading == copy[row["role"]] else heading
        if tag.lower().split("-")[0] == "en":
            db.execute(
                "INSERT INTO card_state(object_id, heading) VALUES (?,?)"
                " ON CONFLICT(object_id) DO UPDATE SET heading=excluded.heading",
                (object_id, value),
            )
        elif value is None:
            db.execute(
                "DELETE FROM card_language_heading WHERE object_id=? AND language_id=?",
                (object_id, row["language_id"]),
            )
        else:
            db.execute(
                "INSERT INTO card_language_heading VALUES (?,?,?)"
                " ON CONFLICT(object_id, language_id) DO UPDATE SET heading=excluded.heading",
                (object_id, row["language_id"], value),
            )
        sync_reminder(db, now)


def save_settings(
    db: sqlite3.Connection, story_id: str, template: str, language_id: str | None, now: Moment
) -> None:
    with mutation(db):
        db.execute(
            """
            INSERT INTO card_preferences(story_id, language_id, template) VALUES (?,?,?)
            ON CONFLICT(story_id) DO UPDATE SET
                language_id=excluded.language_id, template=excluded.template
            """,
            (story_id, language_id, template),
        )
    sync_reminder(db, now)


def mark_printed(
    db: sqlite3.Connection, object_ids: list[str], now: Moment,
    *, expected: dict[str, str] | None = None,
) -> int:
    marked = 0
    with mutation(db):
        hub = installation(db)
        for row in _rows_by_ids(db, object_ids):
            if row["story_id"] != hub["story_id"]:
                continue
            card_value = _card(db, row, hub)
            if expected is not None and expected.get(row["id"]) != card_value.fingerprint:
                continue
            db.execute(
                """
                INSERT INTO card_state(object_id, printed_fingerprint) VALUES (?,?)
                ON CONFLICT(object_id) DO UPDATE SET
                    printed_fingerprint=excluded.printed_fingerprint
                """,
                (row["id"], card_value.fingerprint),
            )
            marked += 1
        sync_reminder(db, now)
    return marked


def to_print_cards(db: sqlite3.Connection, story_id: str) -> list[Card]:
    return [c for c in cards(db, story_id) if c.to_print]


def sync_reminder(db: sqlite3.Connection, now: Moment) -> None:
    story_id = installation(db)["story_id"]
    count = 0 if story_id is None else len(to_print_cards(db, story_id))
    with mutation(db):
        signal_issue(db, REMINDER_KEY, "hub", REMINDER_KIND, "reminder", count > 0, now)
