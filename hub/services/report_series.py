from collections import Counter
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from hub.services.reports import Projection
from hub.services.time import HOUR_MS


def hour_label(hour: int) -> str:
    hour %= 24
    return f"{hour % 12 or 12} {'am' if hour < 12 else 'pm'}"


def bucket(day: str, period: str) -> str:
    local = date.fromisoformat(day)
    if period == "month":
        local = local.replace(day=1)
    elif period == "week":
        local -= timedelta(days=local.weekday())
    return local.isoformat()


def calendar_label(day: str, period: str) -> str:
    if period == "hour":
        return hour_label(int(day))
    local = date.fromisoformat(day)
    if period == "month":
        return f"{local:%b %Y}"
    if period == "week":
        return f"Week of {local:%b} {local.day}"
    return f"{local:%a} {local.day}"


def hour_counts(projection: Projection) -> list[tuple[int, int]]:
    zone = ZoneInfo(projection.timezone)
    hours: set[int] = set()
    for opened, closed in projection.sessions:
        start = max(opened, projection.from_ms)
        end = min(closed, projection.to_ms + 1)
        while start < end and len(hours) < 24:
            local = datetime.fromtimestamp(start / 1000, zone)
            hours.add(local.hour)
            start += HOUR_MS - (local.minute * 60 + local.second) * 1000 - local.microsecond // 1000
        if len(hours) == 24:
            break
    counts = Counter(int(row["checkout_hour"]) for row in projection.journeys)
    return [(hour, counts[hour]) for hour in sorted(hours | counts.keys())]


def journey_counts(projection: Projection, period: str) -> dict[str, list[int]]:
    groups: dict[str, list[int]] = {}
    for row in projection.journeys:
        key = (f"{row['checkout_hour']:02}" if period == "hour"
               else bucket(row["checkout_day"], period))
        counts = groups.setdefault(key, [0, 0, 0])
        counts[0] += 1
        counts[1] += row["result"] == "finished"
        counts[2] += row["result"] == "did_not_finish"
    return groups


def issue_counts(projection: Projection, period: str) -> Counter[str]:
    counts: Counter[str] = Counter()
    zone = ZoneInfo(projection.timezone)
    for row in projection.issues:
        local = datetime.fromtimestamp(row["raised_ms"] / 1000, zone)
        key = f"{local.hour:02}" if period == "hour" else bucket(local.date().isoformat(), period)
        counts[key] += 1
    return counts


def _date_keys(first: date, last: date, period: str) -> list[str]:
    day = date.fromisoformat(bucket(first.isoformat(), period))
    keys = []
    while day <= last:
        keys.append(day.isoformat())
        if period == "month":
            day = day.replace(year=day.year + day.month // 12, month=day.month % 12 + 1)
        else:
            day += timedelta(days=7 if period == "week" else 1)
    return keys


def series(
    projection: Projection, first: date, last: date, period: str,
) -> tuple[list[dict[str, Any]], list[tuple[str, int]]]:
    journeys = journey_counts(projection, period)
    issues = issue_counts(projection, period)
    if period == "hour":
        keys = sorted(journeys.keys() | issues.keys()
                      | {f"{hour:02}" for hour, _ in hour_counts(projection)})
    else:
        keys = sorted(set(_date_keys(first, last, period)) | journeys.keys() | issues.keys())
    stack = [
        dict(zip(("day", "total", "finished", "dnf"), (key, *journeys.get(key, [0, 0, 0])),
                 strict=True))
        for key in keys
    ]
    return stack, [(key, issues[key]) for key in keys]
