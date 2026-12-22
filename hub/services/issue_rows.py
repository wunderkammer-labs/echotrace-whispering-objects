import sqlite3
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

from hub.services import cards as cards_service
from hub.services import update_check
from hub.services.exhibit import first_gap
from hub.services.issues import Issue
from hub.services.node_faults import fault_words
from hub.services.time import local_moment
from hub.services.visits import installation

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
    object_id: str | None = None
    action_note: str = ""


@dataclass(frozen=True)
class Context:
    now_ms: int
    timezone: str
    storage_percent: int
    is_staff: bool = False
    hub_settings_available: bool = True


def clock(wall_ms: int, timezone: str) -> str:
    local = local_moment(wall_ms, timezone)
    hour = local.hour % 12 or 12
    suffix = "am" if local.hour < 12 else "pm"
    return f"{hour}:{local.minute:02d} {suffix}"


def moment(wall_ms: int, context: Context, on: str) -> str:
    day = local_moment(wall_ms, context.timezone).date()
    today = local_moment(context.now_ms, context.timezone).date()
    if day == today:
        return clock(wall_ms, context.timezone)
    if day == today - timedelta(days=1):
        return f"{clock(wall_ms, context.timezone)} yesterday"
    return f"{on}{day.strftime('%B')} {day.day}"


def _object_link(issue: Issue) -> Action:
    return Action(f"Open {issue.object_name}", f"/story/objects/{issue.object_id}")


MISSED = {
    False: "visitors near it hear nothing until this is fixed.",
    True: "visitors who place a token hear nothing until this is fixed.",
}


def _silent(db: sqlite3.Connection, issue: Issue, context: Context) -> IssueRow:
    row = db.execute(
        "SELECT a.node_id,s.seen_ms,s.fault,o.role FROM object_node a"
        " JOIN object o ON o.id=a.object_id"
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
    fault = fault_words(row["fault"], row["role"])
    if fault is not None:
        return _row(
            issue,
            f"{issue.object_name} {fault.problem}.",
            f"It is connected, but {MISSED[row['role'] == 'mystery']} {fault.check}"
            " Then reconnect.",
            (RECONNECT, _object_link(issue)),
        )
    if row["role"] == "mystery":
        return _row(
            issue,
            f"{issue.object_name} is not responding.",
            "Visitors who place a token hear nothing, not even a prompt."
            f" Check that {row['node_id']} is switched on and connected.",
            (RECONNECT, _object_link(issue)),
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


def _card_names(cards: list[cards_service.Card]) -> str:
    names = [c.name for c in cards]
    if len(names) <= 1:
        return names[0] if names else ""
    return ", ".join(names[:-1]) + " and " + names[-1]


GAP_PARTS = {
    "whisper": "whisper",
    "prompt": "prompt",
    "conclusion": "conclusion",
    "general": "general prompt",
}


def _missing_detail(db: sqlite3.Connection, issue: Issue) -> str:
    story = installation(db)["story_id"]
    gap = first_gap(db, story, issue.object_id) if story and issue.object_id else None
    if gap is None:
        return ""
    language, part = gap["language"], GAP_PARTS.get(gap["purpose"], "whisper")
    if not gap["has_audio"]:
        return (
            f"Its {language} {part} has no audio, so {language}-speaking visitors hear"
            " nothing there. Add the file on its page."
        )
    return (
        f"Its {language} {part} has no transcript, so {language}-speaking visitors have"
        " nothing to read along with there. Add the file on its page."
    )


def _row(
    issue: Issue, title: str, body: str, actions: tuple[Action, ...], action_note: str = "",
) -> IssueRow:
    severity, icon = SEVERITY[issue.level]
    return IssueRow(
        issue.key, issue.level, severity, icon, title, body, actions, issue.object_id, action_note,
    )


def describe(db: sqlite3.Connection, issue: Issue, context: Context) -> IssueRow:
    system = (Action("Open System", "/system"),)
    hub_settings: tuple[Action, ...] = (Action("Open System", "/system#hub-settings"),)
    settings_note = ""
    if context.is_staff:
        hub_settings = ()
        settings_note = "Ask an administrator"
    elif not context.hub_settings_available:
        hub_settings = ()
        settings_note = "Hub settings aren’t available yet."
    name = issue.object_name
    if issue.kind in ("not_responding", "unassigned"):
        return _silent(db, issue, context)
    if issue.kind == "hub_unreachable":
        return _unreachable(db, issue, context)
    if issue.kind == "token_unseen":
        return _unseen(db, issue, context)
    if issue.kind == "battery_low":
        return _battery(issue)
    if issue.kind == "missing_content":
        return _row(issue, f"{name} is missing a file.", _missing_detail(db, issue),
                    (_object_link(issue),))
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
            "It missed the last update. It still plays. Leave it switched on while the exhibit is"
            " closed. It tries again by itself.",
            () if context.is_staff else system,
            "Ask an administrator" if context.is_staff else "",
        )
    if issue.kind == "storage_full":
        return _row(
            issue,
            "Hub storage is nearly full.",
            f"It is {context.storage_percent}% full. When it is full, changes can’t be saved.",
            hub_settings,
            settings_note,
        )
    if issue.kind == "backup_due":
        last = db.execute(
            "SELECT max(occurred_ms) FROM activity_log WHERE kind='backup_downloaded'"
        ).fetchone()[0]
        if last is None:
            title = "No backup has been made yet. Download one from System."
        else:
            days = max(0, (context.now_ms - last) // 86_400_000)
            ago = "1 day" if days == 1 else f"{days} days"
            title = f"The last backup was {ago} ago. Download a new one from System."
        return _row(
            issue, title, "",
            () if context.is_staff else (Action("Open System", "/system#hub-settings"),),
            "Ask an administrator" if context.is_staff else "",
        )
    if issue.kind == "software_update_available":
        path = db.execute("PRAGMA database_list").fetchone()[2]
        root = Path(path).parents[2] if len(Path(path).parents) > 2 else Path(path).parent
        check = update_check.current(root)
        title = (
            f"Version {check.version} is available. Update the hub from System while"
            " the exhibit is closed."
            if check.available else
            "A software update is available. Update the hub from System while the exhibit"
            " is closed."
        )
        return _row(
            issue, title, "",
            () if context.is_staff else (Action("Open System", "/system#hub-settings"),),
            "Ask an administrator" if context.is_staff else "",
        )
    if issue.kind == "device_log_limit":
        return _row(
            issue,
            "Today’s device log has reached 500 MB.",
            "The hub will keep today’s log and clear older days as space is needed.",
            (Action("Open System", "/system#logs"),),
        )
    if issue.kind == "clock_unconfirmed":
        return _row(
            issue,
            "Check the hub’s date and time.",
            "The hub can’t confirm its clock, so times in Reports may be wrong.",
            hub_settings,
            settings_note,
        )
    if issue.kind == "certificate_expiring":
        return _row(
            issue,
            "A hub security certificate expires soon.",
            "Renew it from System so staff computers keep connecting.",
            () if context.is_staff else system,
            "Ask an administrator" if context.is_staff else "",
        )
    if issue.kind in {"recovery_stick_missing", "recovery_stick_stale"}:
        missing = issue.kind == "recovery_stick_missing"
        return _row(
            issue, "Make a recovery stick." if missing else "Update the recovery stick.",
            "It helps a replacement hub keep this museum’s identity." if missing else
            "The hub’s trust settings changed since the stick was last written.",
            () if context.is_staff else (Action("Open System", "/system#hub-settings"),),
            "Ask an administrator" if context.is_staff else "",
        )
    if issue.kind == "visitor_cards_to_print":
        pending = cards_service.to_print_cards(db, installation(db)["story_id"])
        count = len(pending)
        noun = "card" if count == 1 else "cards"
        verb = "is" if count == 1 else "are"
        next_verb = "it was" if count == 1 else "they were"
        pronoun = "it" if count == 1 else "them"
        return _row(
            issue,
            f"{count} visitor {noun} to print.",
            f"{_card_names(pending)} {verb} new or changed since {next_verb} last printed. "
            f"Print {pronoun} before visitors arrive.",
            (Action("Open Visitor Cards", "/visitor-cards?print=menu"),),
        )
    raise ValueError(f"Unknown issue kind {issue.kind}")


def _counted(n: int, word: str) -> str:
    number = NUMBER_WORDS[n] if n < len(NUMBER_WORDS) else str(n)
    return f"{number} {word}{'' if n == 1 else 's'}"


def summary(rows: list[IssueRow]) -> str:
    reminders = sum(row.level == "reminder" for row in rows)
    return summary_counts(len(rows) - reminders, reminders)


def summary_counts(issues: int, reminders: int) -> str:
    if not issues and not reminders:
        return "Nothing is wrong right now."
    if not issues:
        return f"Nothing is wrong right now. {_counted(reminders, 'reminder')}."
    opening = _counted(issues, "open issue")
    if reminders == 1:
        opening += " and a reminder"
    elif reminders:
        opening += f" and {_counted(reminders, 'reminder').lower()}"
    if issues + reminders == 1:
        return f"{opening}."
    return f"{opening}. The most serious comes first."


def all_clear(object_count: int, is_open: bool = True) -> str:
    if not object_count:
        return ""
    if not is_open:
        if object_count == 1:
            return "Its one object is still checking in overnight."
        return f"All {object_count} objects are still checking in overnight."
    if object_count == 1:
        return "Its one object is checking in, and every token that’s out has been seen recently."
    return (
        f"All {object_count} objects are checking in, and every token that’s out"
        " has been seen recently."
    )
