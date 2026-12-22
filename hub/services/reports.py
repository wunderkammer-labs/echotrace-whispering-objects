import sqlite3
import statistics
from dataclasses import dataclass
from typing import Any

from hub.services.time import MINUTE_MS, local_moment

OVERLOOKED_FLOOR = 20
OUTAGE_KINDS = ("not_responding", "missing_content")


def _minutes(ms: int) -> float:
    return round(ms / MINUTE_MS, 1)


def _share(count: int, total: int) -> str:
    if total == 0:
        return f"{count} (not available)"
    return f"{count} ({round(count * 100.0 / total, 1)}%)"


def _clock(ms: int, timezone: str) -> str:
    local = local_moment(ms, timezone)
    return f"{local.hour}:{local.minute:02d}"


def _stamp(ms: int, timezone: str) -> str:
    local = local_moment(ms, timezone)
    return local.strftime("%Y-%m-%d %H:%M")


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    return round(statistics.median(values), 1)


OBJECT_ISSUE_WORDING = {
    "not_responding": "{name} is silent",
    "unassigned": "{name} has no node",
    "missing_content": "{name} is missing a file",
    "old_settings": "{name} is on older settings",
    "old_release": "{name} is on older software",
}
GENERAL_ISSUE_WORDING = {
    "hub_unreachable": (
        "The hub cannot reach the objects", "The hub could not reach the objects",
    ),
    "storage_full": ("Hub storage is nearly full", "Hub storage was nearly full"),
    "clock_unconfirmed": (
        "The hub clock needs checking", "The hub clock needed checking",
    ),
    "certificate_expiring": (
        "A hub certificate is expiring soon", "A hub certificate was expiring soon",
    ),
    "visitor_cards_to_print": (
        "Visitor cards need printing", "Visitor cards needed printing",
    ),
}


ISSUE_KIND_NAMES = {
    "not_responding": "Object silent",
    "unassigned": "Object has no node",
    "missing_content": "Missing file",
    "old_settings": "Older settings",
    "old_release": "Older software",
    "hub_unreachable": "Hub can’t reach the objects",
    "storage_full": "Storage nearly full",
    "clock_unconfirmed": "Clock needs checking",
    "certificate_expiring": "Certificate expiring",
    "visitor_cards_to_print": "Cards to print",
    "battery_low": "Battery low",
    "token_unseen": "Token not seen",
    "backup_due": "Backup due",
    "device_log_limit": "Device logs full",
    "recovery_stick_missing": "No recovery stick",
    "recovery_stick_stale": "Recovery stick out of date",
    "software_update_available": "Update available",
}


def issue_kind_name(kind: str) -> str:
    return ISSUE_KIND_NAMES.get(kind, kind.replace("_", " ").capitalize())


def issue_wording(issue: dict[str, Any], token_number: str | None = None) -> str:
    kind = str(issue["kind"])
    resolved = issue["resolved_ms"] is not None
    if issue["subject"] == "token":
        level = "very low" if issue["token_battery"] == "very_low" else "low"
        if kind == "battery_low":
            if resolved:
                return "A token’s battery was low."
            if token_number:
                return f"Token {token_number}’s battery is {level}."
            return f"A token’s battery is {level}."
        if kind == "token_unseen":
            if resolved:
                return "A token had not been seen for hours."
            if token_number:
                return f"Token {token_number} has not been seen for hours."
            return "A token has not been seen for hours."
    name = str(issue["object_name"] or "An object")
    if kind in OBJECT_ISSUE_WORDING:
        return OBJECT_ISSUE_WORDING[kind].format(name=name)
    if kind in GENERAL_ISSUE_WORDING:
        return GENERAL_ISSUE_WORDING[kind][1 if resolved else 0]
    return "An issue was recorded."


def issues_in_range(
    db: sqlite3.Connection, story_id: str, from_ms: int, to_ms: int,
) -> list[dict[str, Any]]:
    return [
        dict(row)
        for row in db.execute(
            "SELECT f.id,f.object_id,f.subject,f.kind,f.level,f.raised_ms,f.resolved_ms,"
            "o.name AS object_name,t.number AS token_number,t.battery AS token_battery"
            " FROM issue_fact f LEFT JOIN object o ON o.id=f.object_id"
            " LEFT JOIN active_issue a ON a.fact_id=f.id"
            " LEFT JOIN token t ON t.id=CASE WHEN f.subject='token'"
            " THEN substr(a.key,instr(a.key,'/')+1) END"
            " WHERE f.story_id=? AND f.raised_ms BETWEEN ? AND ?"
            " ORDER BY f.raised_ms,f.id",
            (story_id, from_ms, to_ms),
        )
    ]


@dataclass(frozen=True)
class ObjectMeasures:
    journeys: int
    heard: int
    noticed: int
    started: int
    missing: int
    prompted: int
    plays: int
    waits: int

    @property
    def overlooked(self) -> str:
        return next(iter(self.overlooked_figures), "")

    @property
    def overlooked_figures(self) -> tuple[str, ...]:
        if self.noticed < OVERLOOKED_FLOOR:
            return ()
        ratios = (
            ("heard", (self.heard, self.journeys)),
            ("stopped", (self.started, self.noticed)),
            ("through", (self.heard, self.started)),
        )
        return tuple(key for key, (count, base) in ratios if base and count * 2 < base)

    @property
    def often_wait(self) -> bool:
        return self.waits * 2 > self.plays


class Projection:
    def __init__(
        self, db: sqlite3.Connection, story_id: str, from_ms: int, to_ms: int,
        languages: tuple[str, ...] = (), *, as_of_ms: int | None = None,
    ):
        self.story_id = story_id
        self.from_ms = from_ms
        self.to_ms = to_ms
        story = db.execute("SELECT * FROM story WHERE id=?", (story_id,)).fetchone()
        self.name = str(story["name"])
        self.timezone = str(
            db.execute("SELECT timezone FROM installation WHERE id=1").fetchone()["timezone"]
        )
        condition = "story_id=? AND checkout_ms BETWEEN ? AND ?"
        parameters: tuple[object, ...] = (story_id, from_ms, to_ms)
        if languages:
            condition += f" AND checkout_language_id IN ({','.join('?' for _ in languages)})"
            parameters += languages
        scope = f"SELECT id FROM journey WHERE {condition}"
        self.objects = [
            dict(row)
            for row in db.execute(
                "SELECT o.id,o.name,o.location,o.role,o.position,o.removed_ms,o.added_ms"
                " FROM object o WHERE o.story_id=? AND (o.removed_ms IS NULL OR EXISTS ("
                "SELECT 1 FROM exhibit_session s WHERE s.story_id=o.story_id"
                " AND s.opened_ms<o.removed_ms AND s.opened_ms<=?"
                " AND coalesce(s.closed_ms,o.removed_ms)>=?)) ORDER BY o.position",
                (story_id, to_ms, from_ms),
            )
        ]
        if from_ms > to_ms:
            self.objects = []
        self.journeys = [
            dict(row)
            for row in db.execute(
                "SELECT id,checkout_language_id,checkout_language_name,checkout_ms,"
                "checkout_day,checkout_hour,result,first_whisper_ms,conclusion_ms,"
                "duration_ms,listening_ms,timezone,observed_end_ms,end_reason,checkout_boot,"
                "checkout_mono_ms,checkout_confirmed FROM journey"
                f" WHERE {condition} ORDER BY checkout_ms,id", parameters,
            )
        ]
        names = {
            str(row["checkout_language_id"]): str(row["checkout_language_name"])
            for row in self.journeys
        }
        missing = [language for language in languages if language not in names]
        if missing:
            placeholders = ",".join("?" for _ in missing)
            for row in db.execute(
                "SELECT checkout_language_id,coalesce(l.name,max(j.checkout_language_name)) AS name"
                " FROM journey j LEFT JOIN language l ON l.id=j.checkout_language_id"
                f" WHERE j.story_id=? AND checkout_language_id IN ({placeholders})"
                " GROUP BY checkout_language_id", (story_id, *missing),
            ):
                names[str(row["checkout_language_id"])] = str(row["name"])
        self.languages = [{"id": key, "name": name} for key, name in names.items()]
        self.journey_objects: dict[str, dict[str, sqlite3.Row]] = {}
        for row in db.execute(
            f"SELECT * FROM journey_object WHERE journey_id IN ({scope})", parameters
        ):
            self.journey_objects.setdefault(str(row["journey_id"]), {})[
                str(row["object_id"])
            ] = row
        self.hear_order: dict[str, list[tuple[str, int]]] = {}
        for row in db.execute(
            "SELECT js.journey_id,js.object_id,js.occurred_ms FROM journey_step js"
            " JOIN playback_fact p ON p.id=js.playback_id"
            f" WHERE p.kind='whisper' AND js.journey_id IN ({scope})"
            " ORDER BY js.occurred_ms,js.event_id",
            parameters,
        ):
            self.hear_order.setdefault(str(row["journey_id"]), []).append(
                (str(row["object_id"]), int(row["occurred_ms"]))
            )
        self.playbacks: dict[tuple[str, str | None], tuple[int, int]] = {}
        for row in db.execute(
            "WITH listened AS (SELECT DISTINCT p.id,p.object_id,p.language_id,p.waited"
            " FROM playback_fact p JOIN playback_listener l ON l.playback_id=p.id"
            " JOIN journey j ON j.id=l.journey_id WHERE p.kind='whisper'"
            f" AND j.id IN ({scope}))"
            " SELECT object_id,language_id,count(*) AS plays,sum(waited) AS waits"
            " FROM listened GROUP BY object_id,language_id UNION ALL"
            " SELECT object_id,NULL,count(DISTINCT id),"
            " count(DISTINCT CASE WHEN waited=1 THEN id END)"
            " FROM listened GROUP BY object_id",
            parameters,
        ):
            self.playbacks[(row["object_id"], row["language_id"])] = (
                row["plays"], row["waits"],
            )
        self.placements: dict[str, list[sqlite3.Row]] = {}
        for row in db.execute(
            f"SELECT * FROM placement_fact WHERE journey_id IN ({scope})"
            " ORDER BY placed_ms,id",
            parameters,
        ):
            self.placements.setdefault(str(row["journey_id"]), []).append(row)
        self.missing_by_journey: dict[str, set[str]] = {}
        for row in db.execute(
            "SELECT m.object_id,f.journey_id FROM placement_missing m"
            " JOIN placement_fact f ON f.id=m.placement_id"
            f" WHERE f.journey_id IN ({scope}) AND f.outcome='prompt'",
            parameters,
        ):
            self.missing_by_journey.setdefault(str(row["journey_id"]), set()).add(
                str(row["object_id"])
            )
        self.issues = issues_in_range(db, story_id, from_ms, to_ms)
        observed_to = min(as_of_ms, to_ms) if as_of_ms is not None else to_ms
        self.sessions = [
            (int(row["opened_ms"]), min(int(row["closed_ms"] or observed_to), observed_to))
            for row in db.execute(
                "SELECT opened_ms,closed_ms FROM exhibit_session WHERE story_id=?"
                " AND opened_ms <= ? AND (closed_ms IS NULL OR closed_ms >= ?) ORDER BY opened_ms",
                (story_id, observed_to, from_ms),
            )
        ]
        self.outages: dict[str, list[tuple[int, int]]] = {}
        for row in db.execute(
            "SELECT object_id,raised_ms,resolved_ms FROM issue_fact WHERE story_id=?"
            " AND object_id IS NOT NULL AND level='fix_now' AND kind IN (?,?)"
            " AND raised_ms <= ? AND (resolved_ms IS NULL OR resolved_ms >= ?)",
            (story_id, *OUTAGE_KINDS, to_ms, from_ms),
        ):
            self.outages.setdefault(str(row["object_id"]), []).append((
                int(row["raised_ms"]), int(row["resolved_ms"] or to_ms),
            ))
        self.updated = {
            str(row["object_id"]): int(row["saved_ms"])
            for row in db.execute(
                "SELECT o.id AS object_id,MAX(w.saved_ms) AS saved_ms FROM whisper_update w"
                " JOIN object o ON o.id=w.object_id"
                " WHERE o.story_id=? AND w.saved_ms BETWEEN ? AND ? GROUP BY o.id",
                (story_id, from_ms, to_ms),
            )
        }

    def journeys_in_language(self, language_id: str) -> list[dict[str, Any]]:
        return [
            row for row in self.journeys if str(row["checkout_language_id"]) == language_id
        ]

    def ended(self) -> list[dict[str, Any]]:
        return [row for row in self.journeys if row["result"] != "in_progress"]

    def mystery_split(self) -> dict[str, int]:
        split = {"first_time": 0, "after_prompt": 0, "prompted_gone": 0, "never": 0}
        for row in self.ended():
            rows = [
                place for place in self.placements.get(str(row["id"]), [])
                if place["outcome"] in ("prompt", "conclusion")
            ]
            if not rows:
                split["never"] += 1
            elif rows[0]["outcome"] == "conclusion":
                split["first_time"] += 1
            elif any(place["outcome"] == "conclusion" for place in rows):
                split["after_prompt"] += 1
            else:
                split["prompted_gone"] += 1
        return split

    def counts(self) -> dict[str, int]:
        counts = {"journeys": 0, "finished": 0, "did_not_finish": 0, "in_progress": 0}
        for row in self.journeys:
            counts["journeys"] += 1
            counts[str(row["result"])] += 1
        return counts

    def completion_rate(self) -> str:
        counts = self.counts()
        ended = counts["finished"] + counts["did_not_finish"]
        if ended == 0:
            return ""
        return f"{round(counts['finished'] * 100.0 / ended, 1):g}%"

    def typical_listening(self) -> str:
        values = [
            _minutes(int(row["listening_ms"]))
            for row in self.ended()
            if row["result"] == "finished" and row["listening_ms"] is not None
        ]
        median = _median(values)
        return "" if median is None else f"{median}"

    def median_whispers(self) -> str:
        marks = (self.journey_objects.get(row["id"], {}) for row in self.journeys)
        values = [float(sum(1 for mark in group.values() if mark["heard"])) for group in marks]
        median = _median(values)
        return "" if median is None else f"{median}"

    def median_journey(self) -> str:
        values = [
            int(row["duration_ms"]) / MINUTE_MS
            for row in self.ended()
            if row["duration_ms"] is not None
        ]
        median = _median(values)
        return "" if median is None else f"{median:g}"

    def object_updated_date(self, object_id: str) -> str:
        added = next(int(obj["added_ms"]) for obj in self.objects if obj["id"] == object_id)
        saved = max(self.updated.get(object_id, added), added)
        if not (self.from_ms <= saved <= self.to_ms):
            return ""
        return local_moment(saved, self.timezone).strftime(
            "%Y-%m-%d"
        )

    def _outage_time(self, object_id: str) -> int:
        intervals = sorted(
            (max(start, opened, self.from_ms), min(end, closed, self.to_ms))
            for start, end in self.outages.get(object_id, [])
            for opened, closed in self.sessions
            if max(start, opened, self.from_ms) < min(end, closed, self.to_ms)
        )
        total, covered_until = 0, self.from_ms
        for start, end in intervals:
            total += max(0, end - max(start, covered_until))
            covered_until = max(covered_until, end)
        return total

    def outage_minutes(self, object_id: str) -> float:
        return round(self._outage_time(object_id) / MINUTE_MS, 1)

    def outage_list(self) -> list[dict[str, Any]]:
        return sorted(
            ({"name": row["name"], "outage": minutes} for row in self.objects
             if (minutes := self.outage_minutes(row["id"]))),
            key=lambda row: row["outage"], reverse=True,
        )

    def had_problems(self, object_id: str) -> bool:
        return self._outage_time(object_id) > 0

    def route(self, journey_id: str) -> list[tuple[str, int]]:
        seen: set[str] = set()
        first = []
        for object_id, heard_ms in self.hear_order.get(journey_id, []):
            if object_id not in seen:
                seen.add(object_id)
                first.append((object_id, heard_ms))
        return first

    def usual_next(self, object_id: str, language_id: str | None = None) -> str:
        next_counts: dict[str, int] = {}
        journeys = self.journeys if language_id is None else self.journeys_in_language(language_id)
        for row in journeys:
            order = self.hear_order.get(str(row["id"]), [])
            next_objects = {nxt for (current, _), (nxt, _) in zip(order, order[1:])
                            if current == object_id and nxt != object_id}
            for nxt in next_objects:
                next_counts[nxt] = next_counts.get(nxt, 0) + 1
        if not next_counts:
            return ""
        best = max(next_counts.values())
        names = sorted(
            str(obj["name"])
            for obj in self.objects
            if next_counts.get(str(obj["id"])) == best
        )
        return names[0]

    def last_heard_did_not_finish(
        self, object_id: str, language_id: str | None = None,
    ) -> tuple[int, int]:
        count = 0
        total = 0
        journeys = self.journeys if language_id is None else self.journeys_in_language(language_id)
        for row in journeys:
            if row["result"] != "did_not_finish":
                continue
            total += 1
            order = self.hear_order.get(str(row["id"]), [])
            if order and order[-1][0] == object_id:
                count += 1
        return count, total

    def prompts_received(self, journey_id: str) -> list[str]:
        names = []
        for place in self.placements.get(journey_id, []):
            if place["outcome"] == "prompt":
                object_id = place["prompt_object_id"]
                name = self.object_name(journey_id, object_id) if object_id else "General prompt"
                names.append(name)
        return names

    def object_name(self, journey_id: str, object_id: str) -> str:
        mark = self.journey_objects.get(journey_id, {}).get(object_id)
        if mark:
            return str(mark["object_name"])
        return next((str(obj["name"]) for obj in self.objects if obj["id"] == object_id), "")

    def placements_text(self, journey_id: str) -> str:
        return "; ".join(str(place["outcome"]) for place in self.placements.get(journey_id, []))

    def summary_row(self, exported_ms: int) -> list[str]:
        counts = self.counts()
        split = self.mystery_split()
        placed = sum(1 for row in self.journeys if self.placements.get(str(row["id"])))
        return [
            self.name,
            local_moment(self.from_ms, self.timezone).strftime(
                "%Y-%m-%d"
            ),
            local_moment(self.to_ms, self.timezone).strftime(
                "%Y-%m-%d"
            ),
            ", ".join(language["name"] for language in self.languages),
            str(counts["journeys"]),
            str(counts["finished"]),
            str(counts["did_not_finish"]),
            str(counts["in_progress"]),
            self.completion_rate(),
            self.typical_listening(),
            self.median_whispers(),
            str(sum(1 for obj in self.objects if obj["role"] == "whisper")),
            str(placed),
            str(split["first_time"]),
            str(split["after_prompt"]),
            str(split["prompted_gone"]),
            str(split["never"]),
            str(len(self.issues)),
            _stamp(exported_ms, self.timezone),
        ]

    def daily_rows(self) -> list[list[str]]:
        rows: dict[tuple[str, str], list[int]] = {}
        for language in self.languages:
            for row in self.journeys_in_language(str(language["id"])):
                key = (str(row["checkout_day"]), str(language["id"]))
                entry = rows.setdefault(key, [0, 0, 0, 0])
                entry[0] += 1
                if row["result"] == "finished":
                    entry[1] += 1
                elif row["result"] == "did_not_finish":
                    entry[2] += 1
                else:
                    entry[3] += 1
        return [
            [day, language_name, str(counts[0]), str(counts[1]), str(counts[2]), str(counts[3])]
            for (day, language_id), counts in sorted(rows.items())
            for language_name in [
                language["name"]
                for language in self.languages
                if str(language["id"]) == language_id
            ]
        ]

    def object_measures(self, object_id: str, language_id: str | None = None) -> ObjectMeasures:
        journeys = self.journeys if language_id is None else self.journeys_in_language(language_id)
        heard = noticed = started = missing = prompted = 0
        for journey in journeys:
            journey_id = str(journey["id"])
            fields = self.journey_objects.get(journey_id, {}).get(object_id)
            if fields is not None:
                heard += int(fields["heard"])
                noticed += int(fields["noticed"])
                started += int(fields["started"])
            if any(place["outcome"] == "prompt" for place in self.placements.get(journey_id, [])):
                prompted += 1
                missing += object_id in self.missing_by_journey.get(journey_id, set())
        plays, waits = self.playbacks.get((object_id, language_id), (0, 0))
        return ObjectMeasures(
            len(journeys), heard, noticed, started, missing, prompted, plays, waits
        )

    def object_rows(self) -> list[list[str]]:
        rows = []
        for obj in self.objects:
            if obj["role"] != "whisper":
                continue
            object_id = str(obj["id"])
            for language in self.languages:
                language_id = str(language["id"])
                measures = self.object_measures(object_id, language_id)
                last_count, last_total = self.last_heard_did_not_finish(object_id, language_id)
                overlooked = (
                    "not enough journeys" if measures.noticed < OVERLOOKED_FLOOR
                    else "yes" if measures.overlooked else "no"
                )
                rows.append(
                    [
                        str(obj["name"]),
                        str(obj["location"]),
                        str(language["name"]),
                        str(measures.journeys),
                        _share(measures.heard, measures.journeys),
                        str(measures.noticed),
                        _share(measures.started, measures.noticed),
                        _share(measures.heard, measures.started),
                        self.usual_next(object_id, language_id),
                        _share(measures.missing, measures.prompted),
                        _share(last_count, last_total),
                        str(measures.plays),
                        str(measures.waits),
                        overlooked,
                        "yes" if measures.often_wait else "no",
                        "yes" if self.had_problems(object_id) else "no",
                        str(self.outage_minutes(object_id)),
                        self.object_updated_date(object_id),
                    ]
                )
        return rows

    def journey_rows(self) -> list[list[str]]:
        rows = []
        for number, row in enumerate(self.journeys, start=1):
            journey_id = str(row["id"])
            order = self.route(journey_id)
            names = [self.object_name(journey_id, object_id) for object_id, _ in order]
            gaps = [
                round((later - earlier) / MINUTE_MS, 1)
                for (_, earlier), (_, later) in zip(order, order[1:])
            ]
            rows.append(
                [
                    str(number),
                    str(row["checkout_day"]),
                    _clock(int(row["checkout_ms"]), str(row["timezone"])),
                    "" if row["duration_ms"] is None else str(_minutes(int(row["duration_ms"]))),
                    str(row["checkout_language_name"]),
                    {
                        "finished": "Finished",
                        "did_not_finish": "Did not finish",
                        "in_progress": "In progress",
                    }[str(row["result"])],
                    ""
                    if row["conclusion_ms"] is None
                    else _clock(int(row["conclusion_ms"]), str(row["timezone"])),
                    "; ".join(names),
                    "; ".join(str(gap) for gap in gaps),
                    "; ".join(self.prompts_received(journey_id)),
                    self.placements_text(journey_id),
                ]
            )
        return rows

    def issue_label(self, issue: dict[str, Any]) -> str:
        if issue["object_id"]:
            return str(issue["object_name"])
        if issue["subject"] == "token":
            return "Token"
        return "General"

    def issue_rows(self) -> list[list[str]]:
        levels = {"fix_now": "Fix now", "check_today": "Check today", "reminder": "Reminder"}
        return [
            [
                _stamp(int(issue["raised_ms"]), self.timezone),
                ""
                if issue["resolved_ms"] is None
                else _stamp(int(issue["resolved_ms"]), self.timezone),
                self.issue_label(issue),
                issue_kind_name(str(issue["kind"])),
                levels[str(issue["level"])],
                issue_wording(issue),
            ]
            for issue in self.issues
        ]
