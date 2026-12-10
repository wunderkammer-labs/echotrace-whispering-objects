from sqlite3 import Connection
from uuid import uuid4

import pytest

from hub.db.store import mutation
from hub.services.clock_state import mark_confirmed
from hub.services.diagnostics import Diagnostics, log_health
from hub.services.registry import READY_MS
from tests.unit.visit_harness import HUB0, NODE0, WALL0, Visit

SETTLED_MS = 120_000


def issues(db: Connection, kind: str, subject: str | None = None) -> list[tuple[int, int | None]]:
    rows = db.execute(
        "SELECT raised_ms,resolved_ms FROM issue_fact WHERE kind=? AND object_id IS ?"
        " ORDER BY raised_ms",
        (kind, subject),
    )
    return [tuple(row) for row in rows]


def watch(visit: Visit) -> Diagnostics:
    return Diagnostics(visit.db, visit.registry, HUB0)


def test_closed_exhibit_refuses_visitor_activity_but_keeps_health_and_staff_records(
    gallery: Connection, ids: dict[str, str]
) -> None:
    visit = Visit(gallery, ids)
    visit.exhibit.close(str(uuid4()), frozenset({ids["token_a"]}), visit.at(1_000))
    assert not visit.exhibit.admitting()
    event = visit.whisper(str(uuid4()), NODE0 + 1_100)
    with pytest.raises(ValueError, match="closed or paused"):
        visit.deliver(event, 1_100, admitting=False)
    assert visit.lease(NODE0 + 1_200, 1_200, admitting=False) is None
    with pytest.raises(ValueError):
        visit.exhibit.check_out(str(uuid4()), ids["token_b"], ids["en"], visit.at(1_300))
    visit.health(NODE0 + 1_400, 1_400)
    log_health(gallery, visit.node, {"uptime_s": 2, "fault": "none"}, visit.at(1_400))
    assert gallery.execute("SELECT count(*) FROM device_log").fetchone()[0] == 1
    assert gallery.execute("SELECT count(*) FROM playback_fact").fetchone()[0] == 0
    kinds = [row[0] for row in gallery.execute("SELECT kind FROM activity_log ORDER BY id")]
    assert kinds == ["exhibit_opened", "exhibit_closed"]
    assert visit.registry.snapshot(visit.node, False)["eligible_visits"] == []


def test_readiness_needs_a_recent_report_current_settings_and_no_fault(
    gallery: Connection, ids: dict[str, str]
) -> None:
    visit = Visit(gallery, ids)
    seen = HUB0
    assert visit.registry.ready(visit.node, seen + READY_MS - 1)
    assert not visit.registry.ready(visit.node, seen + READY_MS)
    gallery.execute("UPDATE installation SET settings_epoch=settings_epoch+1")
    assert not visit.registry.ready(visit.node, seen + 1)
    visit.applied(10)
    assert visit.registry.ready(visit.node, seen + 10)
    gallery.execute("UPDATE node_state SET fault='audio'")
    assert not visit.registry.ready(visit.node, seen + 10)


def test_unconfirmed_clock_is_raised_only_after_startup_and_cleared_when_confirmed(
    gallery: Connection, ids: dict[str, str]
) -> None:
    visit = Visit(gallery, ids)
    gallery.execute("UPDATE installation SET clock_confirmed=0")
    diagnostics = watch(visit)
    diagnostics.observe(visit.at(SETTLED_MS - 1))
    assert issues(gallery, "clock_unconfirmed") == []
    diagnostics.observe(visit.at(SETTLED_MS))
    diagnostics.observe(visit.at(SETTLED_MS + 1_000))
    assert issues(gallery, "clock_unconfirmed") == [(WALL0 + SETTLED_MS, None)]
    with mutation(gallery):
        mark_confirmed(gallery, WALL0 + SETTLED_MS + 2_000)
    diagnostics.observe(visit.at(SETTLED_MS + 2_000))
    assert issues(gallery, "clock_unconfirmed") == [
        (WALL0 + SETTLED_MS, WALL0 + SETTLED_MS + 2_000)
    ]


def test_old_settings_are_flagged_after_two_minutes_then_cleared_by_resync(
    gallery: Connection, ids: dict[str, str]
) -> None:
    visit = Visit(gallery, ids)
    diagnostics = watch(visit)
    whisper = ids["whisper"]
    old = visit.epochs()["settings_epoch"]
    gallery.execute("UPDATE installation SET settings_epoch=settings_epoch+1")
    diagnostics.observe(visit.at(1_000))
    visit.health(NODE0 + SETTLED_MS, SETTLED_MS, settings_epoch=old)
    diagnostics.observe(visit.at(SETTLED_MS))
    assert issues(gallery, "old_settings", whisper) == []
    diagnostics.observe(visit.at(SETTLED_MS + 1_000))
    assert issues(gallery, "old_settings", whisper) == [(WALL0 + SETTLED_MS + 1_000, None)]
    assert issues(gallery, "not_responding", whisper) == []
    visit.applied(SETTLED_MS + 2_000)
    diagnostics.observe(visit.at(SETTLED_MS + 2_000))
    assert issues(gallery, "old_settings", whisper) == [
        (WALL0 + SETTLED_MS + 1_000, WALL0 + SETTLED_MS + 2_000)
    ]


def test_a_silent_node_stays_not_responding_while_closed_after_startup(
    gallery: Connection, ids: dict[str, str]
) -> None:
    visit = Visit(gallery, ids)
    diagnostics = watch(visit)
    whisper, mystery = ids["whisper"], ids["mystery"]
    diagnostics.observe(visit.at(SETTLED_MS - 1))
    assert issues(gallery, "not_responding", whisper) == []
    diagnostics.observe(visit.at(SETTLED_MS))
    diagnostics.observe(visit.at(SETTLED_MS + 5_000))
    assert issues(gallery, "not_responding", whisper) == [(WALL0 + SETTLED_MS, None)]
    assert issues(gallery, "not_responding", mystery) == [(WALL0 + SETTLED_MS, None)]
    visit.health(NODE0 + SETTLED_MS + 6_000, SETTLED_MS + 6_000)
    diagnostics.observe(visit.at(SETTLED_MS + 6_000))
    assert issues(gallery, "not_responding", whisper) == [
        (WALL0 + SETTLED_MS, WALL0 + SETTLED_MS + 6_000)
    ]
    visit.exhibit.close(str(uuid4()), frozenset(), visit.at(SETTLED_MS + 7_000))
    diagnostics.observe(visit.at(3 * SETTLED_MS))
    assert issues(gallery, "not_responding", whisper) == [
        (WALL0 + SETTLED_MS, WALL0 + SETTLED_MS + 6_000),
        (WALL0 + 3 * SETTLED_MS, None),
    ]
    assert issues(gallery, "not_responding", mystery) == [
        (WALL0 + SETTLED_MS, WALL0 + 3 * SETTLED_MS)
    ]
