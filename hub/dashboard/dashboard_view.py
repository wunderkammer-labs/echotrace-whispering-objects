from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from hub.services.issue_rows import clock
from hub.services.operation_snapshot import Today
from hub.services.time import Moment


def cards(
    today: Today, now: Moment, timezone: str, opened_since: str, opened: bool, closed_since: str,
) -> list[tuple[str, str, str]]:
    closed = not opened and bool(closed_since)
    weekday = datetime.fromtimestamp(now.wall_ms / 1000, ZoneInfo(timezone)).strftime("%A")
    tokens = (
        f"{today.tokens_at_desk} of {today.registered_tokens} at the desk."
        if today.registered_tokens else "No tokens registered yet."
    )
    if closed:
        tokens = "Checked in or marked lost at close"
    whispers = _whispers(today, opened_since, opened, closed, weekday)
    if closed:
        journeys = f"{weekday}, out of {today.checkouts} journeys"
    elif today.checkouts:
        journeys = f"Out of {today.checkouts} journeys today"
    else:
        journeys = "No journeys yet today"
    last, last_context = _last_whisper(today, now, timezone, opened)
    heard_label = "Whispers heard" if closed else "Whispers heard today"
    concluded_label = "Conclusions reached" if closed else "Conclusions reached today"
    return [
        ("Tokens out", str(today.tokens_out), tokens),
        (heard_label, str(today.whispers_heard), whispers),
        (concluded_label, str(today.conclusions_reached), journeys),
        ("Last whisper", last, last_context),
    ]


def across(count: int, noun: str) -> str:
    if count == 1:
        return f"At its one {noun}"
    if count == 2:
        return f"Across both {noun}s"
    return f"Across all {count} {noun}s"


def _whispers(today: Today, opened_since: str, opened: bool, closed: bool, weekday: str) -> str:
    if closed:
        return f"{weekday}, final"
    if opened and today.whispering_objects and today.heard_objects >= today.whispering_objects:
        return across(today.whispering_objects, "object")
    if opened and opened_since:
        return f"Since opening at {opened_since}"
    return ""


def _last_whisper(today: Today, now: Moment, timezone: str, opened: bool) -> tuple[str, str]:
    heard = today.last_whisper
    if heard is None:
        return "–", "No whispers yet today"
    local = datetime.fromtimestamp(now.wall_ms / 1000, ZoneInfo(timezone))
    heard_ms = int(heard.timestamp() * 1000)
    timestamp = clock(heard_ms, timezone)
    name = today.last_whisper_object or ""
    if heard.date() == local.date():
        if opened:
            minutes = max(0, (now.wall_ms - heard_ms) // 60_000)
            return (f"{minutes} min ago" if minutes else "Just now"), name
        return timestamp, f"{heard:%A}, {name}"
    if heard.date() == local.date() - timedelta(days=1):
        return timestamp, f"Yesterday, {name}"
    return timestamp, f"{heard:%B} {heard.day}, {heard.year}, {name}"
