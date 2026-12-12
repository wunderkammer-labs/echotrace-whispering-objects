import sqlite3
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from hub.dashboard.staff import current_database
from hub.db.store import connect
from hub.services.diagnostics import signal_issue
from hub.services.issue_rows import Context, IssueRow, all_clear, describe, moment, summary
from hub.services.issues import open_issues
from hub.services.time import Moment
from scripts.staff_demo_server import seed

ZONE = "America/Detroit"
NOW = int(datetime(2026, 10, 2, 15, 0, tzinfo=ZoneInfo(ZONE)).timestamp() * 1000)
CONTEXT = Context(NOW, ZONE, 87)
HOUR = 3_600_000


def at(hour: int, minute: int, day: int = 2) -> int:
    return int(datetime(2026, 10, day, hour, minute, tzinfo=ZoneInfo(ZONE)).timestamp() * 1000)


@pytest.fixture
def db(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    seed(tmp_path / "state", "ready")
    connection = connect(current_database(tmp_path / "state"))
    yield connection
    connection.close()


def raise_issue(
    db: sqlite3.Connection, key: str, subject: str, kind: str, level: str,
    object_id: str | None = None,
) -> IssueRow:
    signal_issue(db, key, subject, kind, level, True, Moment(NOW, 0, "", True), object_id)
    issue = next(issue for issue in open_issues(db) if issue.key == key)
    return describe(db, issue, CONTEXT)


def test_a_silent_object_says_when_it_last_checked_in(db: sqlite3.Connection) -> None:
    db.execute("UPDATE node_state SET seen_ms=? WHERE node_id='node-1'", (at(13, 52),))
    row = raise_issue(db, "silent/object-1", "object", "not_responding", "fix_now", "object-1")
    assert (row.severity, row.icon) == ("Fix now", "circle-x")
    assert row.title == "Lantern Case has gone silent."
    assert row.body == (
        "It hasn’t checked in since 1:52 pm, so visitors near it hear nothing."
        " Check its power and network, then reconnect."
    )
    assert [(action.label, action.primary) for action in row.actions] == [
        ("Try reconnect", True),
        ("Open Lantern Case", False),
    ]


def test_times_read_today_yesterday_or_a_date() -> None:
    assert moment(at(13, 52), CONTEXT, "") == "1:52 pm"
    assert moment(at(17, 2, day=1), CONTEXT, "") == "5:02 pm yesterday"
    assert moment(at(9, 0, day=1) - 24 * HOUR * 30, CONTEXT, "") == "September 1"
    assert moment(at(9, 0, day=1) - 24 * HOUR * 30, CONTEXT, "on ") == "on September 1"


def test_an_object_with_no_node_uses_the_approved_wording(db: sqlite3.Connection) -> None:
    db.execute("DELETE FROM object_node WHERE object_id='object-3'")
    row = raise_issue(db, "silent/object-3", "object", "not_responding", "fix_now", "object-3")
    assert row.title == "Archivist Desk has no node."
    assert row.body == (
        "It stays silent until it has one, so visitors near it hear nothing."
        " Choose a node for it under Node."
    )
    assert [action.label for action in row.actions] == ["Open Archivist Desk"]


def test_unreachable_objects_name_the_last_check_in(db: sqlite3.Connection) -> None:
    db.execute("UPDATE node_state SET seen_ms=?", (at(11, 5),))
    row = raise_issue(db, "hub/reach", "hub", "hub_unreachable", "fix_now")
    assert row.title == "The hub can’t reach the objects."
    assert row.body.startswith("None of the objects has checked in since 11:05 am,")


def test_an_unseen_token_says_whether_it_was_ever_heard(db: sqlite3.Connection) -> None:
    db.execute("INSERT INTO language (id, story_id, name) VALUES ('l', 'story-1', 'English')")
    db.execute(
        "INSERT INTO journey (id, story_id, checkout_language_id, checkout_language_name,"
        " checkout_ms, checkout_day, checkout_hour, timezone, offset_minutes, checkout_boot,"
        " checkout_mono_ms, checkout_confirmed)"
        " VALUES ('j', 'story-1', 'l', 'English', ?, '2026-10-02', 10, ?, -240, 'b', 0, 1)",
        (at(10, 12), ZONE),
    )
    db.execute(
        "INSERT INTO active_visit (token_id, journey_id, generation, language_id,"
        " eligibility_epoch) VALUES ('token-1', 'j', 1, 'l', 0)"
    )
    row = raise_issue(db, "unseen/token-1", "token", "token_unseen", "check_today")
    assert row.title == "Token 07 hasn’t been seen for hours."
    assert row.body == (
        "It went out at 10:12 am and no object has heard it since."
        " It may have left with a visitor, or its battery may be flat."
    )
    db.execute("UPDATE token SET last_seen_ms=? WHERE id='token-1'", (at(11, 40),))
    issue = next(issue for issue in open_issues(db) if issue.key == "unseen/token-1")
    assert describe(db, issue, CONTEXT).body.startswith("It was last heard at 11:40 am.")


@pytest.mark.parametrize(
    ("kind", "level", "title", "body", "actions"),
    [
        ("battery_low", "check_today", "Token 07’s battery is low.",
         "It still works today. Check its battery when it comes back to the desk.",
         ["Open Tokens"]),
        ("storage_full", "check_today", "Hub storage is nearly full.",
         "It is 87% full. When it is full, changes can’t be saved.", ["Open System"]),
        ("clock_unconfirmed", "check_today", "Check the hub’s date and time",
         "The hub can’t confirm its clock, so times in Reports may be wrong.",
         ["Open System"]),
        ("certificate_expiring", "check_today", "A hub security certificate expires soon.",
         "Renew it from System so staff computers keep connecting.", ["Open System"]),
    ],
)
def test_hub_and_token_rows_use_the_approved_wording(
    db: sqlite3.Connection, kind: str, level: str, title: str, body: str, actions: list[str],
) -> None:
    subject = "token" if kind == "battery_low" else "hub"
    key = "battery/token-1" if subject == "token" else f"hub/{kind}"
    row = raise_issue(db, key, subject, kind, level)
    assert (row.title, row.body) == (title, body)
    assert [action.label for action in row.actions] == actions


@pytest.mark.parametrize(
    ("kind", "title", "body", "actions"),
    [
        ("old_settings", "Lantern Case is on older settings.",
         "It still plays, but without your latest changes. Reconnect it to send them.",
         ["Try reconnect", "Open Lantern Case"]),
        ("old_release", "Lantern Case is on older software.",
         "It missed the last update. It still plays. Update it from System.", ["Open System"]),
        ("missing_content", "Lantern Case is missing a file.", "", ["Open Lantern Case"]),
    ],
)
def test_object_rows_use_the_approved_wording(
    db: sqlite3.Connection, kind: str, title: str, body: str, actions: list[str],
) -> None:
    level = "fix_now" if kind == "missing_content" else "check_today"
    row = raise_issue(db, f"{kind}/object-1", "object", kind, level, "object-1")
    assert (row.title, row.body) == (title, body)
    assert [action.label for action in row.actions] == actions


def rows(*levels: str) -> list[IssueRow]:
    return [IssueRow(str(i), level, "", "", "", "", ()) for i, level in enumerate(levels)]


def test_the_summary_line_follows_the_approved_forms() -> None:
    assert summary(rows()) == "Nothing is wrong right now."
    assert summary(rows("reminder")) == "Nothing is wrong right now. One reminder."
    assert summary(rows("reminder", "reminder")) == "Nothing is wrong right now. Two reminders."
    assert summary(rows("fix_now")) == "One open issue."
    assert summary(rows("fix_now", "check_today")) == (
        "Two open issues. The most serious comes first."
    )
    assert summary(rows("fix_now", "check_today", "reminder")) == (
        "Two open issues and a reminder. The most serious comes first."
    )
    assert summary(rows("fix_now", "reminder", "reminder")) == (
        "One open issue and two reminders. The most serious comes first."
    )


def test_the_all_clear_line_counts_objects() -> None:
    assert all_clear(5) == (
        "All 5 objects are checking in, and every token that’s out has been seen recently."
    )
    assert all_clear(1) == (
        "Its one object is checking in, and every token that’s out has been seen recently."
    )
