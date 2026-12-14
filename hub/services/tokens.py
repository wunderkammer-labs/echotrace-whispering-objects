import json
import sqlite3
from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

from hub.services.activity import log_activity
from hub.services.exhibit import Exhibit
from hub.services.issues import TOKEN_UNSEEN_MS
from hub.services.sightings import HubRadio, battery_level
from hub.services.time import Moment
from hub.services.visits import installation

STATUS_LABEL = {"out": "Out", "desk": "At the desk", "lost": "Lost"}
BATTERY_WORDS = {"ok": "OK", "low": "Low", "very_low": "Very low"}
BATTERY_RANK = {"ok": 0, "low": 1, "very_low": 2}
STATUS_RANK = {"out": 0, "lost": 1, "desk": 2}
MINUTE_MS = 60_000
HOUR_MS = 3_600_000
STRONG_RSSI = -70


class TokenError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


CLOSED_MESSAGE = "The exhibit is closed. Open the exhibit to check out tokens."


def clock_ms(wall_ms: int, timezone: str) -> str:
    local = datetime.fromtimestamp(wall_ms / 1000, ZoneInfo(timezone))
    hour = local.hour % 12 or 12
    suffix = "am" if local.hour < 12 else "pm"
    return f"{hour}:{local.minute:02d} {suffix}"


def since_line(wall_ms: int | None, now_ms: int, timezone: str) -> str:
    if wall_ms is None:
        return ""
    if now_ms - wall_ms < MINUTE_MS:
        return "Since just now"
    return f"Since {clock_ms(wall_ms, timezone)}"


def duration_line(age_ms: int) -> str:
    if age_ms < MINUTE_MS:
        return "Just now"
    hours, minutes = divmod(age_ms // MINUTE_MS, 60)
    if hours:
        return f"{hours} h {minutes:02d} min"
    return f"{minutes} min"


def relative_line(age_ms: int) -> str:
    if age_ms < MINUTE_MS:
        return "Just now"
    hours, minutes = divmod(age_ms // MINUTE_MS, 60)
    if hours:
        return f"{hours} h ago"
    return f"{minutes} min ago"


def unseen_line(age_ms: int | None) -> str | None:
    if age_ms is None or age_ms < TOKEN_UNSEEN_MS:
        return None
    return "Not seen for 2 h"


def battery_word(level: str | None) -> str | None:
    return None if level is None else BATTERY_WORDS[level]


def signal_line(rssi: int) -> str:
    return "Strong signal." if rssi >= STRONG_RSSI else "Weak signal."


def retired_in_message(number: str) -> str:
    return f"Token {number} is retired and can't be checked in."


def check_out_retired_message(number: str) -> str:
    return f"Token {number} is retired and can't be checked out."


def journey_lines(heard: int, total: int, missing: list[str]) -> list[str]:
    if heard >= total:
        return [f"{heard} of {total} whispers", "Reached the conclusion"]
    if heard == 0:
        return [f"{heard} of {total} whispers", "Ready for a visitor"]
    if len(missing) <= 2:
        return [f"{heard} of {total} whispers", "Missing " + ", ".join(missing)]
    return [f"{heard} of {total} whispers", f"Missing {len(missing)} whispers"]


class Tokens:
    def __init__(self, db: sqlite3.Connection) -> None:
        self.db = db
        self.exhibit = Exhibit(db)

    def find(self, number: str) -> sqlite3.Row | None:
        row: sqlite3.Row | None = self.db.execute(
            "SELECT * FROM token WHERE number=? AND state!='retired'", (number.strip(),)
        ).fetchone()
        return row

    def _needed(self, number: str) -> sqlite3.Row:
        row = self.find(number)
        if row is None:
            raise TokenError(
                "no_token",
                f"There's no token {number.strip()}. Check the number on the token."
                " If it's new, register it first.",
            )
        return row

    def _any(self, number: str) -> sqlite3.Row | None:
        row: sqlite3.Row | None = self.db.execute(
            "SELECT * FROM token WHERE number=?", (number.strip(),)
        ).fetchone()
        return row

    def check_out_errors(self, number: str) -> str | None:
        row = self._any(number)
        if row is None:
            return (
                f"There's no token {number.strip()}. Check the number on the token."
                " If it's new, register it first."
            )
        if row["state"] == "retired":
            return check_out_retired_message(row["number"])
        if row["reconcile"]:
            return (
                f"Token {row['number']} was restored from backup. Check it in, mark it lost"
                " or retire it before using it again."
            )
        if row["state"] == "out":
            return (
                f"Token {row['number']} is still checked out. It needs to be checked in"
                " before it can be used by another visitor."
            )
        if not installation(self.db)["is_open"]:
            return CLOSED_MESSAGE
        return None

    def check_out(self, number: str, language: str, operation: str, now: Moment) -> str:
        row = self._any(number)
        if row is None:
            raise TokenError(
                "no_token",
                f"There's no token {number.strip()}. Check the number on the token."
                " If it's new, register it first.",
            )
        if row["state"] == "retired":
            raise TokenError("retired", check_out_retired_message(row["number"]))
        if row["reconcile"]:
            raise TokenError(
                "reconcile",
                f"Token {row['number']} was restored from backup. Check it in, mark it lost"
                " or retire it before using it again.",
            )
        if row["state"] == "out":
            raise TokenError(
                "out",
                f"Token {row['number']} is still checked out. It needs to be checked in"
                " before it can be used by another visitor.",
            )
        if not installation(self.db)["is_open"]:
            raise TokenError("closed", CLOSED_MESSAGE)
        if row["state"] == "lost":
            self.exhibit.release(f"{operation}:lost-release", row["id"], "checkin", now)
        journey = self.exhibit.check_out(operation, row["id"], language, now)
        log_activity(self.db, now.wall_ms, "token_checked_out", {"number": row["number"]})
        return journey

    def check_in_note(self, number: str) -> str | None:
        row = self.find(number)
        if row is not None and row["state"] == "desk":
            return (
                f"Token {row['number']} is already at the desk and is ready for the next visitor."
            )
        return None

    def check_in(self, number: str, operation: str, now: Moment) -> None:
        row = self._any(number)
        if row is None:
            raise TokenError(
                "no_token",
                f"There's no token {number.strip()}. Check the number on the token."
                " If it's new, register it first.",
            )
        if row["state"] == "retired":
            raise TokenError("retired", retired_in_message(row["number"]))
        if row["state"] == "desk":
            return
        self.exhibit.release(operation, row["id"], "checkin", now)
        log_activity(self.db, now.wall_ms, "token_checked_in", {"number": row["number"]})

    def checks(self, number: str) -> dict[str, dict[str, str] | None]:
        clean = number.strip()
        row = self._any(clean)
        out = None
        if row is None:
            out = (
                "error",
                "no_token",
                f"There's no token {clean}. Check the number on the token."
                " If it's new, register it first.",
            )
        elif row["state"] == "retired":
            out = ("error", "retired", check_out_retired_message(row["number"]))
        elif row["reconcile"]:
            out = (
                "error",
                "reconcile",
                f"Token {row['number']} was restored from backup. Check it in, mark it lost"
                " or retire it before using it again.",
            )
        elif row["state"] == "out":
            out = (
                "warning",
                "out",
                f"Token {row['number']} is still checked out. It needs to be checked in"
                " before it can be used by another visitor.",
            )
        elif not installation(self.db)["is_open"]:
            out = ("error", "closed", CLOSED_MESSAGE)
        note = None
        if row is not None:
            if row["state"] == "retired":
                note = ("error", "retired", retired_in_message(row["number"]))
            elif row["state"] == "desk":
                note = (
                    "note",
                    "desk",
                    f"Token {row['number']} is already at the desk and is ready"
                    " for the next visitor.",
                )

        def shape(hit: tuple[str, str, str] | None) -> dict[str, str] | None:
            return None if hit is None else {"tone": hit[0], "code": hit[1], "message": hit[2]}

        return {"check-out": shape(out), "check-in": shape(note)}

    def next_number(self, now: Moment) -> str:
        numbers = [int(row["number"]) for row in self.registered_today(now)]
        highest = max(numbers, default=None)
        if highest is None:
            highest = self.db.execute(
                "SELECT max(CAST(number AS INTEGER)) AS n FROM token"
            ).fetchone()["n"]
        return str((highest or 0) + 1)

    def suggested_visit(self) -> dict[str, str] | None:
        row = self.db.execute(
            "SELECT t.number, j.checkout_language_id"
            " FROM token t JOIN active_visit v ON v.token_id=t.id"
            " JOIN journey j ON j.id=v.journey_id"
            " WHERE j.checkout_confirmed=1 ORDER BY j.checkout_ms DESC LIMIT 1"
        ).fetchone()
        return None if row is None else {
            "number": row["number"],
            "language": row["checkout_language_id"],
        }

    def last_checkout_language(self) -> str | None:
        row = self.db.execute(
            "SELECT checkout_language_id FROM journey ORDER BY checkout_ms DESC LIMIT 1"
        ).fetchone()
        return None if row is None else row["checkout_language_id"]

    def mark_lost(self, number: str, operation: str, now: Moment) -> None:
        row = self._needed(number)
        if row["state"] != "out":
            raise TokenError(
                "not_out",
                f"Only a token that is out can be marked lost. Token {row['number']} is not.",
            )
        self.exhibit.release(operation, row["id"], "lost", now)
        log_activity(self.db, now.wall_ms, "token_marked_lost", {"number": row["number"]})

    def retire(self, number: str, operation: str, now: Moment) -> None:
        row = self._needed(number)
        self.exhibit.release(operation, row["id"], "retire", now)
        log_activity(self.db, now.wall_ms, "token_retired", {"number": row["number"]})

    def register_errors(self, number: str, beacon: str) -> tuple[str, str] | None:
        clean = number.strip()
        if not clean:
            return "number", "Enter the token's number."
        used = self.db.execute(
            "SELECT 1 FROM token WHERE number=? AND state!='retired'", (clean,)
        ).fetchone()
        if used:
            return "number", f"Token {clean} is already registered."
        if not beacon.strip():
            return "beacon", "Enter the beacon ID."
        paired = self.db.execute(
            "SELECT 1 FROM token_pairing WHERE beacon_id=?", (beacon.strip(),)
        ).fetchone()
        if paired:
            return "beacon", "That beacon is already registered."
        return None

    def register(self, number: str, beacon: str, nfc: str, now: Moment) -> str:
        error = self.register_errors(number, beacon)
        if error:
            raise TokenError(error[0], error[1])
        paired_nfc = self.db.execute(
            "SELECT 1 FROM token_pairing WHERE nfc_id=?", (nfc,)
        ).fetchone()
        if paired_nfc:
            raise TokenError("tag", "That tag is already registered.")
        token_id = str(uuid4())
        clean = number.strip()
        self.db.execute(
            "INSERT INTO token (id, number, state, status_ms, last_seen_ms, battery)"
            " VALUES (?,?,'desk',?,NULL,NULL)",
            (token_id, clean, now.wall_ms),
        )
        self.db.execute(
            "INSERT INTO token_pairing (token_id, beacon_id, nfc_id) VALUES (?,?,?)",
            (token_id, beacon.strip(), nfc),
        )
        log_activity(
            self.db, now.wall_ms, "token_registered", {"number": clean, "beacon": beacon.strip()}
        )
        return token_id

    def absorb(self, radio: HubRadio, now: Moment) -> None:
        for sighting in radio.known.values():
            row = self.db.execute(
                "SELECT t.id, t.battery FROM token t"
                " JOIN token_pairing p ON p.token_id=t.id WHERE p.beacon_id=?",
                (sighting.beacon,),
            ).fetchone()
            if row is None:
                continue
            seen = now.wall_ms - (now.mono_ms - sighting.mono_ms)
            battery = row["battery"]
            if sighting.battery_mv is not None:
                battery = battery_level(sighting.battery_mv)
            self.db.execute(
                "UPDATE token SET last_seen_ms=?, battery=? WHERE id=?",
                (seen, battery, row["id"]),
            )

    def rows(self, now: Moment) -> list[dict[str, object]]:
        timezone = installation(self.db)["timezone"]
        story = installation(self.db)["story_id"]
        total_whispers = self.db.execute(
            "SELECT count(*) FROM object WHERE story_id=? AND role='whisper'"
            " AND removed_ms IS NULL",
            (story,),
        ).fetchone()[0]
        published = self.db.execute(
            "SELECT count(*) FROM language WHERE story_id=? AND published=1", (story,)
        ).fetchone()[0]
        tokens = self.db.execute(
            "SELECT * FROM token WHERE state!='retired' ORDER BY number"
        ).fetchall()
        rows: list[dict[str, object]] = []
        for token in tokens:
            visit = self.db.execute(
                "SELECT v.journey_id, j.checkout_language_name FROM active_visit v"
                " JOIN journey j ON j.id=v.journey_id WHERE v.token_id=?",
                (token["id"],),
            ).fetchone()
            heard = 0
            missing: list[str] = []
            if visit is not None:
                progress = self.db.execute(
                    "SELECT jo.object_name AS name, jo.heard FROM journey_object jo"
                    " JOIN object o ON o.id=jo.object_id"
                    " WHERE jo.journey_id=? AND o.role='whisper' AND o.removed_ms IS NULL"
                    " ORDER BY o.position",
                    (visit["journey_id"],),
                ).fetchall()
                heard = sum(row["heard"] for row in progress)
                missing = [row["name"] for row in progress if not row["heard"]]
            if token["state"] == "lost":
                journey = ["Journey ended"]
            else:
                journey = journey_lines(heard, total_whispers, missing)
            seen_age = (
                None if token["last_seen_ms"] is None else now.wall_ms - token["last_seen_ms"]
            )
            chip = unseen_line(seen_age) if token["state"] == "out" else None
            last_name = None
            if token["last_seen_object_id"]:
                found = self.db.execute(
                    "SELECT name FROM object WHERE id=?", (token["last_seen_object_id"],)
                ).fetchone()
                last_name = found["name"] if found else None
            attention = token["battery"] in ("low", "very_low") or (
                token["state"] == "out" and chip is not None
            )
            seen_sub = None
            if seen_age is not None and chip is None:
                seen_sub = (
                    relative_line(seen_age)
                    if seen_age < HOUR_MS
                    else clock_ms(token["last_seen_ms"], timezone)
                )
            rows.append(
                {
                    "number": token["number"],
                    "state": token["state"],
                    "status": STATUS_LABEL[token["state"]],
                    "status_sort": STATUS_RANK[token["state"]],
                    "status_sub": (
                        duration_line(now.wall_ms - token["status_ms"])
                        if token["state"] == "out" and token["status_ms"] is not None
                        else since_line(token["status_ms"], now.wall_ms, timezone)
                    ),
                    "language": None if visit is None else visit["checkout_language_name"],
                    "journey": journey,
                    "journey_sort": heard if visit is not None else 0,
                    "last_seen_name": last_name,
                    "last_seen_sort": -seen_age if seen_age is not None else None,
                    "last_seen_sub": seen_sub,
                    "last_seen_chip": chip,
                    "battery": battery_word(token["battery"]),
                    "attention": attention,
                    "languages": published > 1,
                }
            )
        return rows

    def counts(self, rows: list[dict[str, object]]) -> dict[str, int]:
        return {
            "all": len(rows),
            "attention": sum(1 for row in rows if row["attention"]),
            "out": sum(1 for row in rows if row["state"] == "out"),
            "desk": sum(1 for row in rows if row["state"] == "desk"),
            "lost": sum(1 for row in rows if row["state"] == "lost"),
        }

    def registered_today(self, now: Moment) -> list[dict[str, str]]:
        timezone = installation(self.db)["timezone"]
        local = datetime.fromtimestamp(now.wall_ms / 1000, ZoneInfo(timezone))
        day = datetime(local.year, local.month, local.day, tzinfo=ZoneInfo(timezone))
        events = self.db.execute(
            "SELECT details FROM activity_log WHERE kind='token_registered'"
            " AND occurred_ms>=? ORDER BY occurred_ms",
            (int(day.timestamp() * 1000),),
        ).fetchall()
        return [
            {"number": data["number"], "beacon": data["beacon"]}
            for event in events
            for data in [json.loads(event["details"])]
            if data.get("beacon")
        ]

    def heard_beacons(self, now: Moment) -> list[dict[str, object]]:
        timezone = installation(self.db)["timezone"]
        seen = self.db.execute(
            "SELECT s.beacon_id, s.rssi, s.battery_mv, s.seen_wall_ms FROM beacon_sighting s"
            " WHERE NOT EXISTS (SELECT 1 FROM token_pairing p WHERE p.beacon_id=s.beacon_id)"
            " ORDER BY s.rssi DESC"
        ).fetchall()
        return [
            {
                "beacon": row["beacon_id"],
                "signal": signal_line(row["rssi"]),
                "seen": clock_ms(row["seen_wall_ms"], timezone),
                "battery": (
                    battery_word(battery_level(row["battery_mv"]))
                    if row["battery_mv"] is not None
                    else None
                ),
                "hand": index == 0,
            }
            for index, row in enumerate(seen)
        ]
