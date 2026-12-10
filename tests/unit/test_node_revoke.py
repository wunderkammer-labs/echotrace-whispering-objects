from uuid import uuid4

import pytest

from nodes.endpoint import NodeEndpoint
from shared.mqtt_topics import message
from shared.snapshot_pages import pages


def deliver(
    node: NodeEndpoint,
    boot: str,
    recovery: str,
    sequence: int,
    kind: str,
    body: dict[str, object],
) -> None:
    scope: dict[str, object] = {
        "recovery": recovery,
        "connection": node.nonce,
        "hub_boot": boot,
    }
    packet = message("hub", boot, sequence, kind, scope, body)
    node.receive(f"node/n1/{kind.replace('.', '/')}", packet.encode(), 1_000)


def synced() -> tuple[NodeEndpoint, str, str, str]:
    sent: list[tuple[str, bytes, int]] = []
    node = NodeEndpoint("n1", lambda path, data, qos: sent.append((path, data, qos)))
    node.nonce = str(uuid4())
    boot, recovery, journey = (str(uuid4()) for _ in range(3))
    body = {
        "story": str(uuid4()),
        "object": str(uuid4()),
        "gate_rev": 1,
        "eligibility_epoch": 1,
        "settings_epoch": 0,
        "content_epoch": 0,
        "exhibit": "open",
        "settings": None,
        "manifest": [],
        "eligible_visits": [
            {
                "beacon": "t1",
                "journey": journey,
                "generation": 1,
                "language": str(uuid4()),
                "eligibility_epoch": 1,
            }
        ],
    }
    deliver(node, boot, recovery, 1, "sync", pages(body)[0])
    return node, boot, recovery, journey


def granted() -> tuple[NodeEndpoint, str, str, str]:
    node, boot, recovery, journey = synced()
    request = node.lease.request(1_000)
    deliver(
        node,
        boot,
        recovery,
        2,
        "lease.reply",
        {
            "nonce": request["nonce"],
            "gate_rev": 1,
            "eligibility_epoch": 1,
            "valid_ms": 5_000,
        },
    )
    return node, boot, recovery, journey


def test_a_revoke_stops_new_playback_for_the_journey() -> None:
    node, boot, recovery, journey = granted()
    assert node.may_continue(journey, 1_100) is True
    deliver(node, boot, recovery, 3, "command.revoke", {"gate_rev": 2, "eligibility_epoch": 2})
    assert node.may_continue(journey, 1_200) is False
    assert node.eligible == set()


def test_a_lease_deadline_stops_playback_without_a_revoke() -> None:
    node, _, _, journey = granted()
    assert node.may_continue(journey, 5_999) is True
    assert node.may_continue(journey, 6_000) is False


def test_a_hello_clears_state_from_the_previous_connection() -> None:
    node, _, _, _ = synced()
    node.verified = ["a" * 64]
    node.hello(2_000)
    assert node.visits == {}
    assert node.manifest == ()
    assert node.settings is None
    assert node.eligible == set()
    assert node.object_id is None
    assert node.story is None
    assert node.verified == []


def test_a_detected_disconnect_stops_new_starts_but_not_the_running_deadline() -> None:
    node, _, _, journey = granted()
    assert node.may_start(journey, 1_100) is True
    node.lease.disconnect()
    assert node.may_start(journey, 1_100) is False
    assert node.may_continue(journey, 1_100) is True


def reply(node: NodeEndpoint, boot: str, recovery: str, sequence: int, **body: object) -> None:
    deliver(node, boot, recovery, sequence, "lease.reply", body)


def test_a_delayed_grant_still_ends_five_seconds_after_its_request() -> None:
    node, boot, _, journey = synced()
    request = node.lease.request(1_000)
    scope = {"recovery": node.lease.scope.recovery if node.lease.scope else "", "hub_boot": boot}
    late = message(
        "hub",
        boot,
        2,
        "lease.reply",
        {**scope, "connection": node.nonce},
        {"nonce": request["nonce"], "gate_rev": 1, "eligibility_epoch": 1, "valid_ms": 5_000},
    )
    node.receive("node/n1/lease/reply", late.encode(), 5_900)
    assert node.may_continue(journey, 5_999) is True
    assert node.may_continue(journey, 6_000) is False


def test_a_grant_longer_than_five_seconds_is_refused() -> None:
    node, boot, recovery, journey = synced()
    request = node.lease.request(1_000)
    with pytest.raises(ValueError):
        reply(
            node,
            boot,
            recovery,
            2,
            nonce=request["nonce"],
            gate_rev=1,
            eligibility_epoch=1,
            valid_ms=60_000,
        )
    assert node.may_continue(journey, 1_100) is False


def test_a_grant_answering_an_older_request_is_ignored() -> None:
    node, boot, recovery, journey = synced()
    first = node.lease.request(1_000)
    node.lease.request(1_500)
    grant = {"gate_rev": 1, "eligibility_epoch": 1, "valid_ms": 5_000}
    reply(node, boot, recovery, 2, nonce=first["nonce"], **grant)
    assert node.may_continue(journey, 1_100) is False


def test_the_wall_clock_plays_no_part_in_the_deadline() -> None:
    node, boot, recovery, journey = synced()
    request = node.lease.request(1_000)
    reply(
        node,
        boot,
        recovery,
        2,
        nonce=request["nonce"],
        gate_rev=1,
        eligibility_epoch=1,
        valid_ms=5_000,
        wall_ms=9_999_999_999_999,
        clock_ms=9_999_999_999_999,
    )
    assert node.lease.deadline_ms == 6_000


def test_after_reconnecting_a_node_earns_a_new_grant_before_any_sound() -> None:
    node, _, _, journey = granted()
    node.hello(1_200)
    assert node.may_start(journey, 1_300) is False
    assert node.may_continue(journey, 1_300) is False
