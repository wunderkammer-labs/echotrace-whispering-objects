import shutil
from sqlite3 import Connection
from types import SimpleNamespace

import pytest

from hub.services.diagnostics import GRACE_MS, signal_issue
from hub.services.issues import TOKEN_UNSEEN_MS, Badge, Issues, badge, issue_text, open_issues
from tests.unit.visit_harness import HUB0, WALL0, Visit

SETTLED = 120_000


def watch(visit: Visit) -> Issues:
    return Issues(visit.db, visit.registry, HUB0)


def active_keys(db: Connection) -> list[str]:
    return [
        row[0]
        for row in db.execute(
            "SELECT a.key FROM active_issue a JOIN issue_fact f ON f.id=a.fact_id"
            " ORDER BY a.key"
        )
    ]


def facts(db: Connection, kind: str) -> int:
    return int(db.execute("SELECT count(*) FROM issue_fact WHERE kind=?", (kind,)).fetchone()[0])


def test_reach_issue_raises_when_no_object_reports_and_clears_when_one_does(
    gallery: Connection, ids: dict[str, str]
) -> None:
    visit = Visit(gallery, ids)
    engine = watch(visit)
    engine.observe(visit.at(SETTLED))
    assert "hub/reach" in active_keys(gallery)
    gallery.execute("UPDATE node_state SET seen_mono_ms=?", (HUB0 + SETTLED - 1_000,))
    engine.observe(visit.at(SETTLED + 1_000))
    assert "hub/reach" not in active_keys(gallery)


def test_reach_issue_waits_for_settling(gallery: Connection, ids: dict[str, str]) -> None:
    visit = Visit(gallery, ids)
    engine = watch(visit)
    engine.observe(visit.at(SETTLED - 1_000))
    assert "hub/reach" not in active_keys(gallery)


def test_storage_issue_needs_the_grace_window_then_clears(
    gallery: Connection, ids: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    visit = Visit(gallery, ids)
    engine = watch(visit)
    monkeypatch.setattr(
        shutil, "disk_usage", lambda _: SimpleNamespace(used=90, free=10)
    )
    engine.observe(visit.at(SETTLED))
    assert "hub/storage" not in active_keys(gallery)
    engine.observe(visit.at(SETTLED + GRACE_MS))
    assert "hub/storage" in active_keys(gallery)
    monkeypatch.setattr(shutil, "disk_usage", lambda _: SimpleNamespace(used=50, free=50))
    engine.observe(visit.at(SETTLED + GRACE_MS + 1_000))
    assert "hub/storage" not in active_keys(gallery)


def test_battery_issue_follows_level_and_token_state(
    gallery: Connection, ids: dict[str, str]
) -> None:
    visit = Visit(gallery, ids)
    engine = watch(visit)
    gallery.execute("UPDATE token SET battery='low' WHERE id=?", (ids["token_a"],))
    engine.observe(visit.at(SETTLED))
    assert "battery/" + ids["token_a"] in active_keys(gallery)
    gallery.execute("UPDATE token SET battery='very_low' WHERE id=?", (ids["token_a"],))
    engine.observe(visit.at(SETTLED + 1_000))
    assert facts(gallery, "battery_low") == 1
    gallery.execute("UPDATE token SET battery='ok' WHERE id=?", (ids["token_a"],))
    engine.observe(visit.at(SETTLED + 2_000))
    assert "battery/" + ids["token_a"] not in active_keys(gallery)
    gallery.execute(
        "UPDATE token SET state='lost',battery='very_low' WHERE id=?", (ids["token_a"],)
    )
    engine.observe(visit.at(SETTLED + 3_000))
    assert "battery/" + ids["token_a"] not in active_keys(gallery)


def test_unseen_issue_fires_hours_after_checkout_and_clears_on_sighting(
    gallery: Connection, ids: dict[str, str]
) -> None:
    visit = Visit(gallery, ids)
    engine = watch(visit)
    engine.observe(visit.at(SETTLED))
    assert "unseen/" + ids["token_a"] not in active_keys(gallery)
    gallery.execute("UPDATE journey SET checkout_ms=?", (WALL0 - 3 * TOKEN_UNSEEN_MS,))
    engine.observe(visit.at(SETTLED + 1_000))
    assert "unseen/" + ids["token_a"] in active_keys(gallery)
    gallery.execute("UPDATE token SET last_seen_ms=?", (WALL0 + SETTLED,))
    engine.observe(visit.at(SETTLED + 2_000))
    assert "unseen/" + ids["token_a"] not in active_keys(gallery)


def test_unseen_issue_ignores_a_restarted_hub_counter(
    gallery: Connection, ids: dict[str, str]
) -> None:
    visit = Visit(gallery, ids)
    engine = watch(visit)
    gallery.execute("UPDATE journey SET checkout_mono_ms=?", (HUB0 - 3 * TOKEN_UNSEEN_MS,))
    gallery.execute("UPDATE journey SET checkout_ms=?", (WALL0 + SETTLED - 60_000,))
    engine.observe(visit.at(SETTLED))
    assert "unseen/" + ids["token_a"] not in active_keys(gallery)
    gallery.execute("UPDATE token SET last_seen_ms=?", (WALL0 - 3 * TOKEN_UNSEEN_MS,))
    engine.observe(visit.at(SETTLED + 1_000))
    assert "unseen/" + ids["token_a"] in active_keys(gallery)


def test_badge_forms_match_the_boards(gallery: Connection, ids: dict[str, str]) -> None:
    visit = Visit(gallery, ids)
    now = visit.at(SETTLED)
    assert badge(gallery, now) == Badge(True, "ready", "System ready", 0)
    signal_issue(
        gallery, "silent/whisper", "object", "not_responding", "fix_now", True, now, ids["whisper"]
    )
    assert badge(gallery, now).text == "Fix now: Whisper is silent"
    assert badge(gallery, now, tablet=True).text == "Fix now: 1 issue"
    signal_issue(gallery, "hub/reach", "hub", "hub_unreachable", "fix_now", True, now)
    assert badge(gallery, now).text == "Fix now: 2 issues"
    signal_issue(gallery, "hub/storage", "hub", "storage_full", "check_today", True, now)
    assert badge(gallery, now) == Badge(True, "fix_now", "Fix now: 3 issues", 3)
    gallery.execute("DELETE FROM active_issue WHERE key='hub/reach'")
    assert badge(gallery, now) == Badge(True, "fix_now", "Fix now: 2 issues", 2)
    gallery.execute("DELETE FROM active_issue WHERE key='silent/whisper'")
    assert badge(gallery, now).text == "Check today: hub storage is nearly full"
    signal_issue(gallery, "reminder/x", "hub", "clock_unconfirmed", "reminder", True, now)
    assert badge(gallery, now).text == "Check today: hub storage is nearly full"
    issues = open_issues(gallery)
    assert [issue.level for issue in issues] == ["check_today", "reminder"]


def test_issue_text_names_tokens_and_objects(gallery: Connection, ids: dict[str, str]) -> None:
    visit = Visit(gallery, ids)
    now = visit.at(SETTLED)
    signal_issue(gallery, "battery/t", "token", "battery_low", "check_today", True, now)
    signal_issue(gallery, "unseen/t", "token", "token_unseen", "check_today", True, now)
    issues = {issue.key: issue for issue in open_issues(gallery)}
    assert issues["battery/t"].token_number is None
    assert issue_text(issues["unseen/t"]) == "Token None has not been seen for hours"
    signal_issue(
        gallery, "battery/" + ids["token_a"], "token", "battery_low", "check_today", True, now
    )
    gallery.execute("UPDATE token SET battery='very_low' WHERE id=?", (ids["token_a"],))
    issues = {issue.key: issue for issue in open_issues(gallery)}
    assert issue_text(issues["battery/" + ids["token_a"]]) == "Token 07 battery very low"
