import json
import sqlite3
from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

from hub.db.store import mutation
from hub.services.activity import log_activity
from hub.services.device_log import write as log_device
from hub.services.exhibit import Exhibit
from hub.services.issues import TOKEN_UNSEEN_MS
from hub.services.sightings import HubRadio, battery_level
from hub.services.time import HOUR_MS, MINUTE_MS, Moment
from hub.services.visits import installation, previous_operation, record

STATUS_LABEL = {"out": "Out", "desk": "At the desk", "lost": "Lost"}
BATTERY_WORDS = {"ok": "OK", "low": "Low", "very_low": "Very low"}
BATTERY_RANK = {"ok": 0, "low": 1, "very_low": 2}
STATUS_RANK = {"out": 0, "lost": 1, "desk": 2}
STRONG_RSSI = -70
DETECTION_LOG_GAP_MS = 10 * 60_000
REGISTER_FRESH_MS = 2 * 60_000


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
    return f"Not seen for {age_ms // HOUR_MS} h"


def battery_word(level: str | None) -> str | None:
    return None if level is None else BATTERY_WORDS[level]


def signal_line(rssi: int) -> str:
    return "Strong signal." if rssi >= STRONG_RSSI else "Weak signal."


def no_token_message(number: str) -> str:
    return (
        f"There’s no token {number}. Check the number on the token."
        " If it’s new, register it first."
    )


def retired_out_message(number: str) -> str:
    return f"Token {number} is retired and can’t be checked out."


def retired_in_message(number: str) -> str:
    return f"Token {number} is retired and can’t be checked in."


def reconcile_message(number: str) -> str:
    return (
        f"Token {number} was restored from backup. Check it in, mark it lost"
        " or retire it before using it again."
    )


def still_out_message(number: str) -> str:
    return (
        f"Token {number} is still checked out. It needs to be checked in"
        " before it can be used by another visitor."
    )


def at_desk_message(number: str) -> str:
    return f"Token {number} is already at the desk and is ready for the next visitor."


def journey_lines(
    state: str, heard: int, total: int, missing: list[str], finished: bool
) -> list[str]:
    count = f"{heard} of {total} whispers"
    if state == "desk":
        return [count, "Ready for a visitor"]
    if finished:
        return [count, "Reached the conclusion"]
    if not missing:
        return [count]
    if len(missing) <= 2:
        return [count, "Missing " + ", ".join(missing)]
    return [count, f"Missing {len(missing)} whispers"]


Hit = tuple[str, str, str]


def refuse(hit: Hit | None) -> None:
    if hit is not None:
        raise TokenError(hit[1], hit[2])


def shaped(hit: Hit | None) -> dict[str, str] | None:
    return None if hit is None else {"tone": hit[0], "code": hit[1], "message": hit[2]}


def tag_owner(db: sqlite3.Connection, tag: str) -> str:
    row = db.execute(
        "SELECT t.number FROM token_pairing p JOIN token t ON t.id=p.token_id WHERE p.nfc_id=?",
        (tag,),
    ).fetchone()
    return f"This tag is already token {row['number']}." if row else ""


class Tokens:
    def __init__(self, db: sqlite3.Connection) -> None:
        self.db = db
        self.exhibit = Exhibit(db)

    def find(self, number: str) -> sqlite3.Row | None:
        row = self._any(number)
        return None if row is None or row["state"] == "retired" else row

    def _needed(self, number: str) -> sqlite3.Row:
        row = self.find(number)
        if row is None:
            raise TokenError("no_token", no_token_message(number.strip()))
        return row

    def _registered(self, number: str) -> sqlite3.Row:
        row = self._any(number)
        if row is None:
            raise TokenError("no_token", no_token_message(number.strip()))
        return row

    def _any(self, number: str) -> sqlite3.Row | None:
        row: sqlite3.Row | None = self.db.execute(
            "SELECT * FROM token WHERE ltrim(number,'0')=ltrim(?,'0')"
            " ORDER BY state='retired' LIMIT 1",
            (number.strip(),),
        ).fetchone()
        return row

    def _check_out_refusal(self, row: sqlite3.Row) -> Hit | None:
        if row["state"] == "retired":
            return "error", "retired", retired_out_message(row["number"])
        if row["reconcile"]:
            return "error", "reconcile", reconcile_message(row["number"])
        if row["state"] == "out":
            return "warning", "out", still_out_message(row["number"])
        if not installation(self.db)["is_open"]:
            return "error", "closed", CLOSED_MESSAGE
        return None

    def _check_in_refusal(self, row: sqlite3.Row) -> Hit | None:
        if row["state"] == "retired":
            return "error", "retired", retired_in_message(row["number"])
        if row["state"] == "desk":
            return "note", "desk", at_desk_message(row["number"])
        return None

    def check_out(self, number: str, language: str, operation: str, now: Moment) -> str:
        row = self._registered(number)
        refuse(self._check_out_refusal(row))
        if row["state"] == "lost":
            self.exhibit.release(f"{operation}:lost-release", row["id"], "checkin", now)
        journey = self.exhibit.check_out(operation, row["id"], language, now)
        log_activity(self.db, now.wall_ms, "token_checked_out", {"number": row["number"]})
        return journey

    def at_desk(self, number: str) -> bool:
        row = self.find(number)
        return row is not None and row["state"] == "desk"

    def check_in(self, number: str, operation: str, now: Moment) -> None:
        with mutation(self.db):
            row = self._registered(number)
            if row["state"] == "desk":
                return
            refuse(self._check_in_refusal(row))
            token = row["id"]
            if previous_operation(self.db, operation, "checkin", token) is not None:
                return
            active = self.db.execute(
                "SELECT 1 FROM active_visit WHERE token_id=?", (token,)
            ).fetchone()
            self.exhibit.release(operation, token, "checkin", now)
            if active is None:
                current = installation(self.db)
                if current["story_id"] is not None:
                    record(
                        self.db, str(uuid4()), "checkin", current["story_id"],
                        now, now, current["timezone"],
                    )
            log_activity(self.db, now.wall_ms, "token_checked_in", {"number": row["number"]})

    def checks(self, number: str) -> dict[str, dict[str, str] | None]:
        clean = number.strip()
        row = self._any(clean)
        if row is None:
            missing: Hit = ("error", "no_token", no_token_message(clean))
            return {"check-out": shaped(missing), "check-in": shaped(missing)}
        return {
            "check-out": shaped(self._check_out_refusal(row)),
            "check-in": shaped(self._check_in_refusal(row)),
        }

    def next_number(self, now: Moment) -> str:
        numbers = [
            int(token["number"])
            for token in self.registered_today(now)
            if token["number"].isdigit()
        ]
        highest = max(numbers, default=None)
        if highest is None:
            highest = self.db.execute(
                "SELECT max(CAST(number AS INTEGER)) AS n FROM token WHERE number GLOB '[0-9]*'"
            ).fetchone()["n"]
        width = self.db.execute(
            "SELECT max(length(number)) AS w FROM token WHERE number NOT GLOB '*[^0-9]*'"
        ).fetchone()["w"] or 2
        return str((highest or 0) + 1).zfill(width)

    def main_language(self) -> str | None:
        row = self.db.execute(
            "SELECT main_language_id FROM story WHERE id=?", (installation(self.db)["story_id"],)
        ).fetchone()
        return None if row is None else row["main_language_id"]

    def mark_lost(
        self, number: str, operation: str, now: Moment, actor_id: str | None = None,
    ) -> None:
        row = self._needed(number)
        if row["state"] != "out":
            raise TokenError(
                "not_out",
                f"Only a token that is out can be marked lost. Token {row['number']} is not.",
            )
        self.exhibit.release(operation, row["id"], "lost", now)
        log_activity(
            self.db, now.wall_ms, "token_marked_lost", {"number": row["number"]},
            actor_id=actor_id,
        )

    def retire(
        self, number: str, operation: str, now: Moment, actor_id: str | None = None,
    ) -> None:
        row = self._needed(number)
        self.exhibit.release(operation, row["id"], "retire", now)
        log_activity(
            self.db, now.wall_ms, "token_retired", {"number": row["number"]}, actor_id=actor_id,
        )

    def register_errors(self, number: str, beacon: str) -> tuple[str, str] | None:
        clean = number.strip()
        if not clean:
            return "number", "Enter the token’s number."
        used = self.find(clean)
        if used is not None:
            return "number", f"Token {used['number']} is already registered."
        if not beacon.strip():
            return "beacon", "Enter the beacon ID."
        paired = self.db.execute(
            "SELECT t.number FROM token_pairing p JOIN token t ON t.id=p.token_id"
            " WHERE p.beacon_id=?",
            (beacon.strip(),),
        ).fetchone()
        if paired:
            return "beacon", f"This beacon is already token {paired['number']}."
        return None

    def register(
        self, number: str, beacon: str, nfc: str, now: Moment, actor_id: str | None = None,
    ) -> str:
        error = self.register_errors(number, beacon)
        if error:
            raise TokenError(error[0], error[1])
        if taken := tag_owner(self.db, nfc):
            raise TokenError("tag", taken)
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
            self.db, now.wall_ms, "token_registered", {"number": clean, "beacon": beacon.strip()},
            actor_id=actor_id,
        )
        return token_id

    def absorb(self, radio: HubRadio, now: Moment) -> None:
        for sighting in radio.known.values():
            row = self.db.execute(
                "SELECT t.id, t.number, t.battery, t.last_seen_ms FROM token t"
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
            previous = row["last_seen_ms"]
            if (
                battery == row["battery"] and previous is not None
                and seen - previous < DETECTION_LOG_GAP_MS
            ):
                continue
            log_device(
                self.db, f"Token {row['number']}",
                "Warning" if battery in ("low", "very_low") else "Information",
                "token_detected",
                f"rssi {sighting.rssi}; battery {battery or 'unknown'}",
                now,
            )

    def rows(self, now: Moment) -> list[dict[str, object]]:
        timezone = installation(self.db)["timezone"]
        story = installation(self.db)["story_id"]
        total_whispers = self.db.execute(
            "SELECT count(*) FROM object WHERE story_id=? AND role='whisper'"
            " AND removed_ms IS NULL",
            (story,),
        ).fetchone()[0]
        tokens = self.db.execute(
            "SELECT * FROM token WHERE state!='retired' ORDER BY number"
        ).fetchall()
        rows: list[dict[str, object]] = []
        for token in tokens:
            visit = self.db.execute(
                "SELECT v.journey_id, j.checkout_language_name, j.result FROM active_visit v"
                " JOIN journey j ON j.id=v.journey_id WHERE v.token_id=?",
                (token["id"],),
            ).fetchone()
            heard = 0
            missing: list[str] = []
            if visit is not None:
                progress = self.db.execute(
                    "SELECT o.name, coalesce(jo.heard, 0) AS heard FROM object o"
                    " LEFT JOIN journey_object jo ON jo.object_id=o.id AND jo.journey_id=?"
                    " WHERE o.story_id=? AND o.role='whisper' AND o.removed_ms IS NULL"
                    " ORDER BY o.position",
                    (visit["journey_id"], story),
                ).fetchall()
                heard = sum(row["heard"] for row in progress)
                missing = [row["name"] for row in progress if not row["heard"]]
            if token["reconcile"]:
                journey = [
                    "Restored from backup",
                    "Check it in, mark it lost or retire it before using it again.",
                ]
            elif token["state"] == "lost":
                journey = ["Journey ended"]
            else:
                journey = journey_lines(
                    token["state"],
                    heard,
                    total_whispers,
                    missing,
                    visit is not None and visit["result"] == "finished",
                )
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
            attention = token["reconcile"] or token["battery"] in ("low", "very_low") or (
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
                    "last_seen_sort": token["last_seen_ms"],
                    "last_seen_sub": seen_sub,
                    "last_seen_chip": chip,
                    "battery": battery_word(token["battery"]),
                    "battery_sort": (
                        None if token["battery"] is None else BATTERY_RANK[token["battery"]]
                    ),
                    "attention": attention,
                    "reconcile": bool(token["reconcile"]),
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
            " AND s.seen_wall_ms>=? ORDER BY s.rssi DESC",
            (now.wall_ms - REGISTER_FRESH_MS,),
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
