import json
import subprocess
import sys

import pytest

from sim.broker import MemoryBroker, Message
from sim.clock import FakeClock
from sim.node import ROLES, SimNode
from sim.radio import BeaconSighting


def test_wall_adjustment_does_not_change_elapsed_time() -> None:
    clock = FakeClock(100)
    clock.advance(3.5)
    clock.set_wall_time(20)
    clock.advance(0.5)
    assert (clock.monotonic, clock.wall_time) == (4, 20.5)
    with pytest.raises(ValueError):
        clock.advance(-1)


def test_broker_routes_to_matching_subscriptions_in_publication_order() -> None:
    broker = MemoryBroker()
    filtered = broker.subscribe("fixture/+/sample")
    all_fixtures = broker.subscribe("fixture/#")
    broker.publish("fixture", b"root")
    broker.publish("fixture/a/sample", b"first")
    broker.publish("fixture/b/sample", b"second")
    assert all_fixtures.get_nowait() == Message("fixture", b"root")
    for name, value in (("a", b"first"), ("b", b"second")):
        assert filtered.get_nowait() == Message(f"fixture/{name}/sample", value)
        assert all_fixtures.get_nowait() == Message(f"fixture/{name}/sample", value)
    broker.unsubscribe(filtered)
    broker.publish("fixture/a/sample", b"third")
    assert filtered.empty()


def test_beacon_sample_is_available_to_the_scanner() -> None:
    node = SimNode("combined")
    node.inject({"kind": "beacon", "beacon": "synthetic", "rssi": -62})
    assert node.radio.sightings.get_nowait() == BeaconSighting("synthetic", -62)


@pytest.mark.parametrize("role", ROLES)
def test_node_process_accepts_samples_in_every_role(role: str) -> None:
    samples = [
        {"kind": "advance", "seconds": 1.5},
        {"kind": "distance", "mm": 300},
        {"kind": "beacon", "beacon": "synthetic", "rssi": -62},
        {"kind": "placement", "tag": "tag-example"},
        {"kind": "placement", "tag": None},
        {"kind": "distance", "mm": True},
        {"kind": "distance", "mm": 250},
    ]
    result = subprocess.run(
        [sys.executable, "-m", "sim.node", "--role", role],
        input="".join(json.dumps(sample) + "\n" for sample in samples),
        capture_output=True,
        check=True,
        text=True,
    )
    events = [json.loads(line) for line in result.stdout.splitlines()]
    assert len(events) == len(samples)
    assert all(
        event["role"] == role and event["at"] == 1.5 for event in events if "error" not in event
    )
    assert events[1]["mm"] == 300
    assert events[2]["rssi"] == -62
    assert events[3]["tag"] == "tag-example"
    assert events[4]["tag"] is None
    assert "error" in events[5]
    assert events[6]["mm"] == 250
