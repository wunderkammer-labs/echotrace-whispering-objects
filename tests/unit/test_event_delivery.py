from dataclasses import replace
from pathlib import Path
from sqlite3 import Connection, Row
from uuid import uuid4

import pytest

from hub.db.store import connect
from hub.services import event_sink
from hub.services.coordinator import Coordinator
from hub.services.event_sink import EventRefused
from hub.services.playback_facts import begin_playback
from hub.services.time import Moment
from nodes.endpoint import NodeEndpoint
from shared.mqtt_topics import Envelope, Scope, message, topic
from tests.unit.visit_harness import NODE0, Visit


def credit(db: Connection) -> tuple[int, int, int]:
    return (
        db.execute("SELECT count(*) FROM playback_fact").fetchone()[0],
        db.execute("SELECT count(*) FROM journey_object WHERE started=1").fetchone()[0],
        db.execute("SELECT count(*) FROM ingest_receipt").fetchone()[0],
    )


def refusal(visit: Visit, event: Envelope, ms: int, **options: bool) -> str:
    with pytest.raises(EventRefused) as caught:
        visit.deliver(event, ms, **options)
    return caught.value.reason


def test_an_older_event_cannot_arrive_after_a_newer_one(
    gallery: Connection, ids: dict[str, str]
) -> None:
    visit = Visit(gallery, ids)
    older = visit.whisper(str(uuid4()), NODE0 + 100)
    newer = visit.whisper(str(uuid4()), NODE0 + 200)
    assert visit.deliver(newer, 300) == "accepted"
    assert refusal(visit, older, 300) == "stale"
    assert visit.deliver(newer, 400) == "duplicate"
    assert credit(gallery) == (1, 1, 1)


def test_a_committed_event_is_acknowledged_again_after_reconnect(
    gallery: Connection, ids: dict[str, str]
) -> None:
    visit = Visit(gallery, ids)
    committed = visit.whisper(str(uuid4()), NODE0 + 100)
    unsent = visit.whisper(str(uuid4()), NODE0 + 150)
    assert visit.deliver(committed, 200) == "accepted"
    visit.connect(1_000)
    assert visit.deliver(committed, 1_100) == "duplicate"
    assert refusal(visit, unsent, 1_100) == "stale_scope"
    assert credit(gallery) == (1, 1, 1)


def test_a_reused_event_id_with_different_content_is_a_conflict(
    gallery: Connection, ids: dict[str, str]
) -> None:
    visit = Visit(gallery, ids)
    original = visit.whisper(str(uuid4()), NODE0 + 100)
    assert visit.deliver(original, 200) == "accepted"
    altered = replace(original, body={**original.body, "occurrence_ms": NODE0 + 101})
    assert refusal(visit, altered, 300) == "conflict"


def test_a_crash_while_projecting_leaves_no_partial_credit(
    gallery: Connection, ids: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    visit = Visit(gallery, ids)
    event = visit.whisper(str(uuid4()), NODE0 + 100)

    def crash(
        db: Connection, context: Row, body: dict[str, object], now: Moment, kind: str
    ) -> None:
        begin_playback(db, context, body, now, kind)
        raise RuntimeError("power lost")

    monkeypatch.setattr(event_sink, "begin_playback", crash)
    with pytest.raises(RuntimeError):
        visit.deliver(event, 200)
    assert credit(gallery) == (0, 0, 0)
    monkeypatch.undo()
    assert visit.deliver(event, 300) == "accepted"
    assert visit.deliver(event, 400) == "duplicate"
    assert credit(gallery) == (1, 1, 1)


def test_committed_credit_survives_reopening_the_database(
    gallery: Connection, ids: dict[str, str], tmp_path: Path
) -> None:
    visit = Visit(gallery, ids)
    assert visit.deliver(visit.whisper(str(uuid4()), NODE0 + 100), 200) == "accepted"
    gallery.close()
    reopened = connect(tmp_path / "hub.db")
    try:
        assert credit(reopened) == (1, 1, 1)
    finally:
        reopened.close()


def test_an_unsupported_protocol_version_is_refused_without_binding(
    gallery: Connection, ids: dict[str, str]
) -> None:
    visit = Visit(gallery, ids)
    gallery.execute("DELETE FROM node_state")
    hello = message(
        visit.node,
        str(uuid4()),
        1,
        "hello",
        None,
        {"nonce": str(uuid4()), "versions": [2], "clock_ms": 0, "release": "3.0.0"},
    )
    with pytest.raises(ValueError, match="Unsupported node protocol"):
        visit.registry.hello(hello, visit.at(0))
    assert gallery.execute("SELECT count(*) FROM node_state").fetchone()[0] == 0


def test_a_message_in_another_protocol_version_has_no_scope(
    gallery: Connection, ids: dict[str, str]
) -> None:
    visit = Visit(gallery, ids)
    event = replace(visit.whisper(str(uuid4()), NODE0 + 100), v=2)
    assert refusal(visit, event, 200) == "stale_scope"


def test_retained_or_stale_hub_commands_are_ignored_by_a_node() -> None:
    sent: list[tuple[str, bytes, int]] = []
    node = NodeEndpoint("n1", lambda path, data, qos: sent.append((path, data, qos)))
    node.hello(0)
    node.eligible = {"journey"}
    hub_boot = str(uuid4())
    current: dict[str, object] = {
        "recovery": str(uuid4()),
        "connection": node.nonce,
        "hub_boot": hub_boot,
    }
    node.lease.sync(Scope.parse(current), 1, 1)
    revoke: dict[str, object] = {"gate_rev": 9, "eligibility_epoch": 9}
    path = topic("n1", "command/revoke")
    retained = message("hub", hub_boot, 1, "command.revoke", current, revoke)
    node.receive(path, retained.encode(), 10, retained=True)
    old_connection: dict[str, object] = {**current, "connection": str(uuid4())}
    node.receive(
        path, message("hub", hub_boot, 2, "command.revoke", old_connection, revoke).encode(), 10
    )
    old_hub = message("hub", str(uuid4()), 3, "command.revoke", current, revoke)
    node.receive(path, old_hub.encode(), 10)
    assert node.eligible == {"journey"}
    node.receive(path, message("hub", hub_boot, 4, "command.revoke", current, revoke).encode(), 10)
    assert node.eligible == set()


def test_a_retained_message_is_refused_by_the_hub(gallery: Connection, ids: dict[str, str]) -> None:
    visit = Visit(gallery, ids)
    coordinator = Coordinator(gallery, visit.hub_boot, lambda *_: None)
    event = visit.whisper(str(uuid4()), NODE0 + 100)
    with pytest.raises(ValueError, match="Retained"):
        coordinator.receive(topic(visit.node, "events"), event.encode(), visit.at(200), True)


def acknowledgements(visit: Visit, clock_recovery: bool) -> tuple[Coordinator, list[Envelope]]:
    replies: list[Envelope] = []
    coordinator = Coordinator(
        visit.db,
        visit.hub_boot,
        lambda path, data, qos: replies.append(Envelope.decode(data)),
        clock_recovery=clock_recovery,
    )
    return coordinator, replies


def test_refused_events_carry_a_stable_reason(gallery: Connection, ids: dict[str, str]) -> None:
    visit = Visit(gallery, ids)
    coordinator, replies = acknowledgements(visit, False)
    early = visit.whisper(str(uuid4()), NODE0 + 9_000)
    coordinator.receive(topic(visit.node, "events"), early.encode(), visit.at(200))
    assert replies[-1].body == {
        "event_id": early.id,
        "status": "rejected",
        "reason": "outside_window",
    }
    good = visit.whisper(str(uuid4()), NODE0 + 300)
    coordinator.receive(topic(visit.node, "events"), good.encode(), visit.at(300))
    assert replies[-1].body == {"event_id": good.id, "status": "accepted"}


def test_events_during_clock_recovery_are_retried_not_refused(
    gallery: Connection, ids: dict[str, str]
) -> None:
    visit = Visit(gallery, ids)
    coordinator, replies = acknowledgements(visit, True)
    event = visit.whisper(str(uuid4()), NODE0 + 100)
    coordinator.receive(topic(visit.node, "events"), event.encode(), visit.at(200))
    assert replies[-1].body == {"event_id": event.id, "status": "retry"}
    assert credit(gallery) == (0, 0, 0)


def test_a_retired_token_leaves_a_connected_node_empty(
    gallery: Connection, ids: dict[str, str]
) -> None:
    visit = Visit(gallery, ids)
    sent: list[tuple[str, bytes, int]] = []
    node = NodeEndpoint(visit.node, lambda path, data, qos: sent.append((path, data, qos)))
    node.nonce = visit.nonce
    coordinator = Coordinator(
        gallery, visit.hub_boot, lambda path, data, qos: sent.append((path, data, qos))
    )
    coordinator.tick(visit.at(100))
    for path, data, _ in sent:
        node.receive(path, data, 1_000)
    assert node.eligible == {visit.journey}
    visit.exhibit.release("retire", ids["token_a"], "retire", visit.at(200))
    sent.clear()
    coordinator.tick(visit.at(300))
    for path, data, _ in sent:
        node.receive(path, data, 1_000)
    assert node.eligible == set()
    assert node.visits == {}


def test_a_delayed_heard_after_retirement_earns_no_credit(
    gallery: Connection, ids: dict[str, str]
) -> None:
    visit = Visit(gallery, ids)
    playback = str(uuid4())
    assert visit.deliver(visit.whisper(playback, NODE0 + 100), 100) == "accepted"
    delayed = visit.whisper(playback, NODE0 + 200, "whisper.heard")
    visit.exhibit.release("retire", ids["token_a"], "retire", visit.at(300))
    with pytest.raises(EventRefused) as caught:
        visit.sink.accept(delayed, visit.at(400), True)
    assert caught.value.reason == "no_visit"
    assert gallery.execute("SELECT count(*) FROM journey_step").fetchone()[0] == 0
