from dataclasses import asdict
from sqlite3 import Connection
from uuid import uuid4

from hub.services.checks import Checks
from hub.services.registry import Registry
from hub.services.time import Moment
from nodes.event_queue import Events
from shared.mqtt_topics import Envelope, message
from shared.snapshot_pages import SnapshotReader, pages


def test_readiness_attempt_expires_and_cannot_finish_its_retry(
    gallery: Connection,
    ids: dict[str, str],
) -> None:
    hub, node, nonce = (str(uuid4()) for _ in range(3))
    registry = Registry(gallery, hub)
    check = Checks(gallery, registry)
    now = Moment(1_780_000_000_000, 2, hub, True)
    scope = registry.hello(
        message(
            "n1", node, 1, "hello", None, {"nonce": nonce, "versions": [1], "release": "2.0.0"}
        ),
        now,
    )
    original = check.new_check(ids["whisper"], "readiness", now.mono_ms, "test")
    check.expire_checks(10_002)
    retry = check.new_check(ids["whisper"], "readiness", 10_500, "test")
    response = message(
        "n1",
        node,
        2,
        "test.result",
        asdict(scope),
        {
            "check_id": original,
            "result": "ready",
        },
    )
    assert not check.check_result(response, 10_501)
    assert check.check_result(
        message(
            "n1",
            node,
            3,
            "test.result",
            asdict(scope),
            {
                "check_id": retry,
                "result": "ready",
            },
        ),
        10_502,
    )
    assert (
        gallery.execute("SELECT state FROM object_check WHERE id=?", (original,)).fetchone()[0]
        == "expired"
    )


def test_audible_check_in_playing_state_expires_after_the_permission_window(
    gallery: Connection,
    ids: dict[str, str],
) -> None:
    hub, node, nonce = (str(uuid4()) for _ in range(3))
    registry = Registry(gallery, hub)
    check = Checks(gallery, registry)
    now = Moment(1_780_000_000_000, 2, hub, True)
    scope = registry.hello(
        message(
            "n1", node, 1, "hello", None, {"nonce": nonce, "versions": [1], "release": "2.0.0"}
        ),
        now,
    )
    started = check.new_check(ids["whisper"], "audible", now.mono_ms, "test")
    playing = message(
        "n1", node, 2, "test.result", asdict(scope), {"check_id": started, "result": "playing"}
    )
    assert check.check_result(playing, 10_001)

    def state() -> str:
        row = gallery.execute("SELECT state FROM object_check WHERE id=?", (started,)).fetchone()
        return str(row[0])

    check.expire_checks(15_001)
    assert state() == "playing"
    check.expire_checks(15_002)
    assert state() == "failed"
    late = message(
        "n1", node, 3, "test.result", asdict(scope), {"check_id": started, "result": "played"}
    )
    assert not check.check_result(late, 15_003)


def test_event_retry_uses_the_same_message_until_the_hub_acknowledges_it() -> None:
    wire: list[bytes] = []
    queue = Events(wire.append)
    boot = str(uuid4())
    first = message("n1", boot, 1, "notice", None, {})
    second = message("n1", boot, 2, "notice", None, {})
    queue.add(first, 0)
    queue.add(second, 0)
    queue.ready(0)
    queue.ready(2000)
    assert [Envelope.decode(data).id for data in wire] == [first.id, first.id]
    assert not queue.acknowledge({"event_id": second.id, "status": "accepted"})
    assert queue.acknowledge({"event_id": first.id, "status": "duplicate"})
    queue.ready(2001)
    assert Envelope.decode(wire[-1]).id == second.id


def test_large_snapshot_is_applied_only_after_all_pages() -> None:
    snapshot = {
        "gate_rev": 4,
        "manifest": [{"digest": "a" * 64}] * 1000,
        "eligible_visits": [{"journey": str(uuid4())}],
    }
    fragments = pages(snapshot)
    assert len(fragments) > 1
    reader = SnapshotReader()
    for part in fragments[:-1]:
        assert reader.accept(part) is None
    assert reader.accept(fragments[-1]) == snapshot
