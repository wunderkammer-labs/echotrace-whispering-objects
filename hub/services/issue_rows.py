import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from hub.services.issues import Issue

SEVERITY = {
    "fix_now": ("Fix now", "circle-x"),
    "check_today": ("Check today", "triangle-alert"),
    "reminder": ("Reminder", "info"),
}

NUMBER_WORDS = ("No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine")


@dataclass(frozen=True)
class Action:
    label: str
    href: str
    primary: bool = False


RECONNECT = Action("Try reconnect", "", True)


@dataclass(frozen=True)
class IssueRow:
    key: str
    level: str
    severity: str
    icon: str
    title: str
    body: str
    actions: tuple[Action, ...]


@dataclass(frozen=True)
class Context:
    now_ms: int
    timezone: str
    storage_percent: int


def clock(wall_ms: int, timezone: str) -> str:
    local = datetime.fromtimestamp(wall_ms / 1000, ZoneInfo(timezone))
    hour = local.hour % 12 or 12
    suffix = "am" if local.hour < 12 else "pm"
    return f"{hour}:{local.minute:02d} {suffix}"


def moment(wall_ms: int, context: Context, on: str) -> str:
    zone = ZoneInfo(context.timezone)
    day = datetime.fromtimestamp(wall_ms / 1000, zone).date()
    today = datetime.fromtimestamp(context.now_ms / 1000, zone).date()
    if day == today:
        return clock(wall_ms, context.timezone)
    if day == today - timedelta(days=1):
        return f"{clock(wall_ms, context.timezone)} yesterday"
    return f"{on}{day.strftime('%B')} {day.day}"


def _object_link(issue: Issue) -> Action:
    return Action(f"Open {issue.object_name}", f"/story/objects/{issue.object_id}")


def _silent(db: sqlite3.Connection, issue: Issue, context: Context) -> IssueRow:
    row = db.execute(
        "SELECT a.node_id,s.seen_ms FROM object_node a"
        " LEFT JOIN node_state s ON s.node_id=a.node_id WHERE a.object_id=?",
        (issue.object_id,),
    ).fetchone()
    if row is None:
        return _row(
            issue,
            f"{issue.object_name} has no node.",
            "It stays silent until it has one, so visitors near it hear nothing."
            " Choose a node for it under Node.",
            (_object_link(issue),),
        )
    since = moment(row["seen_ms"] or issue.raised_ms, context, "")
    return _row(
        issue,
        f"{issue.object_name} has gone silent.",
        f"It hasn’t checked in since {since}, so visitors near it hear nothing."
        " Check its power and network, then reconnect.",
        (RECONNECT, _object_link(issue)),
    )


def _unreachable(db: sqlite3.Connection, issue: Issue, context: Context) -> IssueRow:
    seen = db.execute(
        "SELECT max(s.seen_ms) FROM node_state s JOIN object_node a ON a.node_id=s.node_id"
    ).fetchone()[0]
    since = moment(seen or issue.raised_ms, context, "")
    return _row(
        issue,
        "The hub can’t reach the objects.",
        f"None of the objects has checked in since {since}, so visitors hear nothing anywhere."
        " Check the hub’s network connection.",
        (Action("Open System", "/system"),),
    )


def _unseen(db: sqlite3.Connection, issue: Issue, context: Context) -> IssueRow:
    row = db.execute(
        "SELECT t.last_seen_ms,j.checkout_ms FROM token t"
        " LEFT JOIN active_visit v ON v.token_id=t.id"
        " LEFT JOIN journey j ON j.id=v.journey_id WHERE t.id=?",
        (issue.key.split("/", 1)[1],),
    ).fetchone()
    last, out = (row["last_seen_ms"], row["checkout_ms"]) if row else (None, None)
    if last is not None and (out is None or last > out):
        when = f"It was last heard at {moment(last, context, 'on ')}."
    else:
        went = moment(out or issue.raised_ms, context, "on ")
        when = f"It went out at {went} and no object has heard it since."
    return _row(
        issue,
        f"Token {issue.token_number} hasn’t been seen for hours.",
        f"{when} It may have left with a visitor, or its battery may be flat.",
        (Action("Open Tokens", "/tokens"),),
    )


def _battery(issue: Issue) -> IssueRow:
    level = "very low" if issue.battery == "very_low" else "low"
    return _row(
        issue,
        f"Token {issue.token_number}’s battery is {level}.",
        "It still works today. Check its battery when it comes back to the desk.",
        (Action("Open Tokens", "/tokens"),),
    )


def _row(issue: Issue, title: str, body: str, actions: tuple[Action, ...]) -> IssueRow:
    severity, icon = SEVERITY[issue.level]
    return IssueRow(issue.key, issue.level, severity, icon, title, body, actions)


def describe(db: sqlite3.Connection, issue: Issue, context: Context) -> IssueRow:
    system = (Action("Open System", "/system"),)
    hub_settings = (Action("Open System", "/system#hub-settings"),)
    name = issue.object_name
    if issue.kind == "not_responding":
        return _silent(db, issue, context)
    if issue.kind == "hub_unreachable":
        return _unreachable(db, issue, context)
    if issue.kind == "token_unseen":
        return _unseen(db, issue, context)
    if issue.kind == "battery_low":
        return _battery(issue)
    if issue.kind == "missing_content":
        return _row(issue, f"{name} is missing a file.", "", (_object_link(issue),))
    if issue.kind == "old_settings":
        return _row(
            issue,
            f"{name} is on older settings.",
            "It still plays, but without your latest changes. Reconnect it to send them.",
            (RECONNECT, _object_link(issue)),
        )
    if issue.kind == "old_release":
        return _row(
            issue,
            f"{name} is on older software.",
            "It missed the last update. It still plays. Update it from System.",
            system,
        )
    if issue.kind == "storage_full":
        return _row(
            issue,
            "Hub storage is nearly full.",
            f"It is {context.storage_percent}% full. When it is full, changes can’t be saved.",
            hub_settings,
        )
    if issue.kind == "clock_unconfirmed":
        return _row(
            issue,
            "Check the hub’s date and time",
            "The hub can’t confirm its clock, so times in Reports may be wrong.",
            hub_settings,
        )
    if issue.kind == "certificate_expiring":
        return _row(
            issue,
            "A hub security certificate expires soon.",
            "Renew it from System so staff computers keep connecting.",
            system,
        )
    raise ValueError(f"Unknown issue kind {issue.kind}")


def _counted(n: int, word: str) -> str:
    number = NUMBER_WORDS[n] if n < len(NUMBER_WORDS) else str(n)
    return f"{number} {word}{'' if n == 1 else 's'}"


def summary(rows: list[IssueRow]) -> str:
    reminders = sum(row.level == "reminder" for row in rows)
    issues = len(rows) - reminders
    if not issues and not reminders:
        return "Nothing is wrong right now."
    if not issues:
        return f"Nothing is wrong right now. {_counted(reminders, 'reminder')}."
    opening = _counted(issues, "open issue")
    if reminders == 1:
        opening += " and a reminder"
    elif reminders:
        opening += f" and {_counted(reminders, 'reminder').lower()}"
    if len(rows) == 1:
        return f"{opening}."
    return f"{opening}. The most serious comes first."


def all_clear(object_count: int) -> str:
    if object_count == 1:
        return "Its one object is checking in, and every token that’s out has been seen recently."
    return (
        f"All {object_count} objects are checking in, and every token that’s out"
        " has been seen recently."
    )
