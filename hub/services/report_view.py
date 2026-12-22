import sqlite3
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from hub.services import report_series
from hub.services.issue_rows import clock
from hub.services.reports import Projection
from hub.services.routine_checks import staff_moment
from hub.services.time import MINUTE_MS, Moment, local_moment

PRESETS = {"today": 1, "last-3": 3, "last-7": 7, "last-30": 30}
RESULTS = {"finished": "Finished", "did_not_finish": "Did not finish", "in_progress": "In progress"}
OBJECT_FILTERS = ("overlooked", "wait", "problems")


@dataclass(frozen=True)
class ReportRange:
    name: str
    first: date
    last: date
    start_ms: int
    end_ms: int

    @property
    def period(self) -> str:
        days = (self.last - self.first).days + 1
        if self.name == "today":
            return "hour"
        return "month" if days > 548 else "week" if days > 60 else "day"


def report_range(
    name: str, start: str, end: str, live: int | None, now_ms: int, timezone: str,
) -> ReportRange:
    zone = ZoneInfo(timezone)
    today = datetime.fromtimestamp(now_ms / 1000, zone).date()
    last = today
    if name == "custom":
        try:
            first, last = date.fromisoformat(start), date.fromisoformat(end)
        except ValueError:
            raise ValueError("Choose a start date and an end date.") from None
        if first > last:
            raise ValueError("The end date must be on or after the start date.")
        if first.year < 2 or last.year > 9998:
            raise ValueError("Choose a date within the calendar.")
        if (last - first).days > 36_525:
            raise ValueError("Choose a range of 100 years or less.")
    elif name == "whole":
        first = datetime.fromtimestamp(live / 1000, zone).date() if live is not None else today
    else:
        if name not in PRESETS:
            raise ValueError("Choose a time range.")
        first = today - timedelta(days=PRESETS[name] - 1)
    start_ms = int(datetime.combine(first, time.min, zone).timestamp() * 1000)
    end_ms = int(datetime.combine(last + timedelta(days=1), time.min, zone).timestamp() * 1000) - 1
    if name == "whole" and live is not None:
        start_ms = max(start_ms, live)
    return ReportRange(name, first, last, start_ms, end_ms)


def journey_languages(db: sqlite3.Connection, story: str) -> dict[str, str]:
    return dict(db.execute(
        "SELECT checkout_language_id,coalesce(l.name,max(j.checkout_language_name)) AS name"
        " FROM journey j LEFT JOIN language l ON l.id=j.checkout_language_id"
        " WHERE j.story_id=? GROUP BY checkout_language_id ORDER BY name,checkout_language_id",
        (story,),
    ).fetchall())


def share(amount: int, total: int) -> int | None:
    return round(100 * amount / total) if total else None


def dates_label(first: date, last: date) -> str:
    if first == last:
        return date_label(first)
    if (first.year, first.month) == (last.year, last.month):
        return f"{first:%B} {first.day} to {last.day}, {last.year}"
    return f"{date_label(first)} to {date_label(last)}"


def date_label(day: date) -> str:
    return f"{day:%B} {day.day}, {day.year}"


def day_at(ms: int, zone: str) -> date:
    return local_moment(ms, zone).date()


def engagement(projection: Projection) -> dict[str, object]:
    counts = projection.counts()
    ended = counts["finished"] + counts["did_not_finish"]
    languages = Counter(row["checkout_language_id"] for row in projection.journeys)
    whispers = projection.median_whispers()
    whisper_total = sum(obj["role"] == "whisper" for obj in projection.objects)
    completion = share(counts["finished"], ended)
    return {
        "cards": [
            ("Journeys", counts["journeys"], "Tokens checked out"),
            ("Completion rate", f"{completion}%" if completion is not None else "–",
             f"{counts['finished']} of {ended} ended journeys"
             if ended else "No journeys have ended"),
            ("Typical listening time", _minutes_label(projection.typical_listening()),
             "First whisper to conclusion"),
            ("Median whispers heard",
             f"{float(whispers):g} of {whisper_total}" if whispers else "–",
             "Per journey"),
        ],
        "languages": [
            (lang["name"], share(languages[lang["id"]], counts["journeys"]))
            for lang in projection.languages
        ],
    }


def _minutes_label(value: str) -> str:
    return f"{float(value):g} min" if value else "–"


def charts(projection: Projection, window: ReportRange) -> dict[str, Any]:
    period = window.period
    journeys, issues = report_series.series(projection, window.first, window.last, period)
    hours = [] if period == "hour" else report_series.hour_counts(projection)
    busiest = max(hours, key=lambda pair: pair[1])[0] if hours else None
    busiest_label = ""
    if busiest is not None:
        first = report_series.hour_label(busiest)
        last = report_series.hour_label(busiest + 1)
        start = first.split()[0] if first[-2:] == last[-2:] else first
        busiest_label = f"{start} to {last}"
    return {
        "period": period,
        "journeys": [
            (report_series.calendar_label(row["day"], period), row["total"],
             row["finished"], row["dnf"]) for row in journeys
        ],
        "issues": [(report_series.calendar_label(key, period), count) for key, count in issues],
        "hours": [(report_series.hour_label(hour), count) for hour, count in hours],
        "busiest": busiest_label,
    }


def object_rows(projection: Projection) -> list[dict[str, Any]]:
    rows = []
    for obj in projection.objects:
        if obj["role"] != "whisper":
            continue
        oid = obj["id"]
        m = projection.object_measures(oid)
        updated = projection.object_updated_date(oid)
        last, unfinished = projection.last_heard_did_not_finish(oid)
        rows.append({
            "id": oid, "name": obj["name"], "location": obj["location"],
            "heard": share(m.heard, m.journeys), "stopped": share(m.started, m.noticed),
            "through": share(m.heard, m.started), "next": projection.usual_next(oid),
            "missing": share(m.missing, m.prompted), "last": share(last, unfinished),
            "failing": m.overlooked_figures, "overlooked": bool(m.overlooked),
            "wait": m.often_wait, "problems": projection.had_problems(oid),
            "outage": projection.outage_minutes(oid), "enough": m.noticed >= 20,
            "updated": date_label(date.fromisoformat(updated)) if updated else "",
            "removed": obj["removed_ms"] is not None,
        })
    return rows


def _journey_summary(
    row: dict[str, Any], trail: list[str], prompts: list[str], now: Moment,
) -> dict[str, Any]:
    duration = row["duration_ms"]
    if row["result"] == "in_progress":
        checkout = Moment(
            row["checkout_ms"], row["checkout_mono_ms"], row["checkout_boot"],
            row["checkout_confirmed"],
        )
        duration = now.elapsed(checkout)
    return_length = "Unavailable" if duration is None else f"{duration / MINUTE_MS:.1f} min"
    return {
        "id": row["id"], "date": date_label(date.fromisoformat(row["checkout_day"])),
        "time": clock(row["checkout_ms"], row["timezone"]), "length": return_length,
        "trail": trail, "prompts": prompts,
        "language": row["checkout_language_name"], "result": row["result"],
        "result_label": RESULTS[row["result"]], "reason": row["end_reason"],
    }


def journey_summary(
    projection: Projection, row: dict[str, Any], now: Moment,
) -> dict[str, Any]:
    oid = row["id"]
    trail = [projection.object_name(oid, obj) for obj, _ in projection.route(oid)]
    return _journey_summary(row, trail, projection.prompts_received(oid), now)


def _journey_detail(
    db: sqlite3.Connection, row: dict[str, Any], summary: dict[str, Any],
    heard: list[tuple[str, int]], now: Moment,
) -> dict[str, Any]:
    identifier = row["id"]
    zone = row["timezone"]
    received = row["checkout_ms"]
    stops = [(received, "Checked out", "", False)]
    stops.extend((ms, "Whisper heard", obj, True) for obj, ms in heard)
    seen: Counter[str] = Counter()
    for place in db.execute(
        "SELECT f.*,p.started_ms,o.name FROM placement_fact f"
        " LEFT JOIN playback_fact p ON p.id=f.playback_id"
        " LEFT JOIN object o ON o.id=f.prompt_object_id"
        " WHERE f.journey_id=? ORDER BY f.placed_ms,f.id", (identifier,),
    ):
        outcome = place["outcome"]
        if outcome == "conclusion":
            label = "Placed the token, the conclusion"
        elif outcome == "prompt":
            label = (f"Placed the token, {place['name']}’s prompt" if place["name"]
                     else "Placed the token, the general prompt")
        else:
            label = "Placed the token"
        if seen[label] and outcome in ("conclusion", "prompt"):
            stops.append((place["started_ms"] or place["placed_ms"], label + " again", "", True))
        else:
            stops.append((place["started_ms"] or place["placed_ms"], label, "", True))
        seen[label] += 1
    ending = {
        "checkin": "Checked in at the desk", "close": "Checked in at Close Exhibit",
        "lost": "Marked lost", "retire": "Token retired", "restore": "Interrupted by restore",
    }.get(row["end_reason"], "")
    if row["result"] == "did_not_finish" and row["observed_end_ms"] is not None:
        stops.append((row["observed_end_ms"], ending or "Journey ended", "", False))
    live = row["result"] == "in_progress"
    end_label = ending
    if row["observed_end_ms"] is not None and ending:
        when = clock(row["observed_end_ms"], zone)
        state = {
            "checkin": "Checked in", "close": "Ended at close", "lost": "Marked lost",
            "retire": "Token retired",
        }.get(row["end_reason"], ending)
        end_label = f"{state} at {when}"
    elif live:
        end_label = "The token is still out"
    ordered: list[dict[str, Any]] = []
    sequence = 0
    previous = received
    for at, label, obj, numbered in sorted(stops, key=lambda entry: entry[0]):
        sequence += numbered
        ordered.append({
            "number": sequence if numbered else "–", "time": clock(at, zone), "event": label,
            "object": obj or "–",
            "gap": f"{(at - previous) / MINUTE_MS:.1f} min" if ordered else "–",
        })
        previous = at
    return {
        "summary": summary, "stops": ordered, "ending": ending, "key": identifier,
        "cards": [
            ("Length", summary["length"],
             f"So far, as of {clock(now.wall_ms, zone)}" if live else "From check-out"),
            ("Whispers heard", len(summary["trail"]), "So far" if live else ""),
            ("Prompts received", len(summary["prompts"]),
             ("None yet" if live else "None") if not summary["prompts"] else ""),
            ("Result", summary["result_label"], end_label),
        ],
    }


def journey_detail(
    db: sqlite3.Connection, projection: Projection, row: dict[str, Any],
) -> dict[str, Any]:
    now = staff_moment(db)
    summary = journey_summary(projection, row, now)
    heard = [
        (projection.object_name(row["id"], obj), ms)
        for obj, ms in projection.route(row["id"])
    ]
    return _journey_detail(db, row, summary, heard, now)


def journey_detail_by_id(
    db: sqlite3.Connection, story_id: str, key: str,
) -> dict[str, Any] | None:
    found = db.execute(
        "SELECT id,checkout_language_id,checkout_language_name,checkout_ms,checkout_day,"
        "checkout_hour,result,first_whisper_ms,conclusion_ms,duration_ms,listening_ms,"
        "timezone,observed_end_ms,end_reason,checkout_boot,checkout_mono_ms,checkout_confirmed"
        " FROM journey WHERE id=? AND story_id=?", (key, story_id),
    ).fetchone()
    if found is None:
        return None
    row = dict(found)
    now = staff_moment(db)
    steps = db.execute(
        "SELECT js.object_id,coalesce(o.name,jo.object_name,'') AS name,js.occurred_ms"
        " FROM journey_step js JOIN playback_fact p ON p.id=js.playback_id"
        " LEFT JOIN object o ON o.id=js.object_id"
        " LEFT JOIN journey_object jo ON jo.journey_id=js.journey_id"
        " AND jo.object_id=js.object_id"
        " WHERE js.journey_id=? AND p.kind='whisper'"
        " ORDER BY js.occurred_ms,js.event_id", (key,),
    ).fetchall()
    heard = [
        (str(step["name"]) or str(step["object_id"]), int(step["occurred_ms"])) for step in steps
    ]
    prompts = [
        str(place["name"]) if place["name"] else "General prompt"
        for place in db.execute(
            "SELECT o.name FROM placement_fact f"
            " LEFT JOIN object o ON o.id=f.prompt_object_id"
            " WHERE f.journey_id=? AND f.outcome='prompt'"
            " ORDER BY f.placed_ms,f.id", (key,),
        )
    ]
    summary = _journey_summary(row, [name for name, _ in heard], prompts, now)
    return _journey_detail(db, row, summary, heard, now)


def sort_rows(rows: list[dict[str, Any]], order: str, reverse: bool) -> list[dict[str, Any]]:
    if not order:
        return rows
    populated = [row for row in rows if row[order] not in (None, "")]
    missing = [row for row in rows if row[order] in (None, "")]

    def value(row: dict[str, Any]) -> Any:
        item = row[order]
        return item.casefold() if isinstance(item, str) else item

    return sorted(populated, key=value, reverse=reverse) + missing


def filtered_objects(
    projection: Projection, find: str, chip: str, order: str, reverse: bool,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, int], str, str, str, bool]:
    rows = object_rows(projection)
    find = find.strip()
    if order not in {"name", "heard", "stopped", "through", "next", "missing", "last"}:
        order = ""
    if chip not in OBJECT_FILTERS:
        chip = "all"
    search = [
        row for row in rows if find.casefold() in f"{row['name']} {row['location']}".casefold()
    ]
    matches = [row for row in search if chip == "all" or row[chip]]
    counts = {
        key: sum(key == "all" or row[key] for row in search)
        for key in ("all", *OBJECT_FILTERS)
    }
    return rows, sort_rows(matches, order, reverse), counts, find, chip, order, reverse
