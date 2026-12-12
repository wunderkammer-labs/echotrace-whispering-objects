from sqlite3 import Connection
from uuid import uuid4

import pytest

from shared.mqtt_topics import message, topic
from tests.unit.visit_harness import NODE0, Visit

DRIFT_MS = 8_000
IDLE_MS = 600_000


def test_events_slightly_ahead_of_the_hub_clock_are_accepted(
    gallery: Connection, ids: dict[str, str]
) -> None:
    visit = Visit(gallery, ids)
    ahead = visit.whisper(str(uuid4()), NODE0 + 1_400)
    assert visit.deliver(ahead, 1_000) == "accepted"


def test_events_too_far_ahead_of_the_hub_clock_are_refused(
    gallery: Connection, ids: dict[str, str]
) -> None:
    visit = Visit(gallery, ids)
    future = visit.whisper(str(uuid4()), NODE0 + 1_600)
    with pytest.raises(ValueError, match="outside the expected receipt window"):
        visit.deliver(future, 1_000)


def test_events_older_than_the_retry_window_are_refused(
    gallery: Connection, ids: dict[str, str]
) -> None:
    visit = Visit(gallery, ids)
    visit.health(NODE0 + 4_000, 4_000)
    late = visit.whisper(str(uuid4()), NODE0 + 4_000)
    with pytest.raises(ValueError, match="outside the expected receipt window"):
        visit.deliver(late, 34_001)


def test_a_drifting_node_clock_is_reanchored_by_health(
    gallery: Connection, ids: dict[str, str]
) -> None:
    visit = Visit(gallery, ids)
    node_ms = NODE0 + IDLE_MS - DRIFT_MS
    visit.applied(IDLE_MS)
    assert visit.lease(node_ms, IDLE_MS) is None
    visit.health(node_ms, IDLE_MS)
    assert visit.lease(node_ms + 50, IDLE_MS + 50) is not None
    started = visit.whisper(str(uuid4()), node_ms + 100)
    assert visit.deliver(started, IDLE_MS + 100) == "accepted"


def test_health_cannot_move_the_node_clock_before_its_hello(
    gallery: Connection, ids: dict[str, str]
) -> None:
    visit = Visit(gallery, ids)
    with pytest.raises(ValueError):
        visit.health(NODE0 - 1, 1_000)


def test_sequence_streams_are_independent(gallery: Connection, ids: dict[str, str]) -> None:
    visit = Visit(gallery, ids)
    visit.health(NODE0 + 500, 500)
    assert visit.sequences == {"control": 2, "health": 1, "events": 0}
    stale_health = message(
        visit.node,
        visit.node_boot,
        1,
        "health",
        visit.connection,
        {
            **visit.epochs(),
            "clock_ms": NODE0 + 600,
            "uptime_s": 1,
            "disk_free_bytes": 1,
            "memory_used_bytes": 1,
            "temp_mc": None,
            "fault": "none",
        },
    )
    with pytest.raises(ValueError, match="Stale node status"):
        visit.registry.update(stale_health, visit.at(600), health=True)
    visit.applied(700)
    first = visit.whisper(str(uuid4()), NODE0 + 800)
    assert first.seq == 1
    assert visit.deliver(first, 800) == "accepted"
    visit.sequences["events"] = 0
    replayed = visit.whisper(str(uuid4()), NODE0 + 900)
    with pytest.raises(ValueError, match="Stale event ordering"):
        visit.deliver(replayed, 900)


def test_hub_is_a_reserved_node_id() -> None:
    with pytest.raises(ValueError, match="Unknown MQTT topic"):
        topic("hub", "health")


def test_a_status_records_the_wall_time_it_arrived(
    gallery: Connection, ids: dict[str, str]
) -> None:
    visit = Visit(gallery, ids)
    visit.health(NODE0 + 500, 500)
    seen = gallery.execute("SELECT seen_ms FROM node_state WHERE node_id=?", (visit.node,))
    assert seen.fetchone()[0] == visit.at(500).wall_ms
