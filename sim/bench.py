import json
import sqlite3
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from uuid import uuid4

from hub.db.store import connect, migrate
from hub.services.coordinator import Coordinator
from hub.services.settings import ObjectSettings, set_defaults
from hub.services.time import Moment
from nodes.endpoint import NodeEndpoint
from shared.mqtt_topics import HUB_CHANNELS, topic
from sim.broker import MemoryBroker, Message
from sim.clock import FakeClock


def seed(db: sqlite3.Connection) -> dict[str, str]:
    story = str(uuid4())
    db.execute("INSERT INTO story(id,name) VALUES (?,'Simulated exhibition')", (story,))
    db.execute("UPDATE installation SET story_id=?,clock_confirmed=1 WHERE id=1", (story,))
    objects = {}
    for i, role in enumerate(("whisper", "whisper", "mystery"), start=1):
        node_id = f"node-{i:02}"
        object_id = str(uuid4())
        objects[node_id] = object_id
        db.execute(
            "INSERT INTO object(id,story_id,public_id,role,name,position,added_ms)"
            " VALUES (?,?,?,?,?,?,0)",
            (object_id, story, node_id, role, f"Simulated object {i}", i),
        )
        db.execute(
            "INSERT INTO node VALUES (?,?, '2.0.0',?,0)",
            (node_id, role if role == "whisper" else "combined", f"fixture-{i}"),
        )
        db.execute("INSERT INTO object_node VALUES (?,?)", (object_id, node_id))
    return objects


def bench(db: sqlite3.Connection) -> dict[str, object]:
    clock = FakeClock(1_780_000_000)
    boot = str(uuid4())
    broker = MemoryBroker()

    def send(path: str, data: bytes, qos: int) -> None:
        broker.publish(path, data)

    core = Coordinator(db, boot, send)
    objects = seed(db)
    nodes = {node: NodeEndpoint(node, send) for node in objects}
    outbound = {
        node: [broker.subscribe(topic(node, channel)) for channel in HUB_CHANNELS] for node in nodes
    }
    inbound = [
        broker.subscribe("node/+/hello"),
        broker.subscribe("node/+/applied"),
        broker.subscribe("node/+/health"),
        broker.subscribe("node/+/test/result"),
        broker.subscribe("node/+/lease/request"),
    ]
    offline: set[str] = set()

    def now() -> Moment:
        return Moment(round(clock.wall_time * 1000), round(clock.monotonic * 1000), boot, True)

    def drain(queues: list[Queue[Message]]) -> list[Message]:
        return [inbox.get_nowait() for inbox in queues if not inbox.empty()]

    def settle() -> None:
        for _ in range(64):
            inputs = drain(inbound)
            for packet in inputs:
                core.receive(packet.topic, packet.payload, now())
            delivered = False
            for node, queues in outbound.items():
                for packet in drain(queues):
                    if node not in offline:
                        nodes[node].receive(packet.topic, packet.payload, now().mono_ms)
                        delivered = True
            if not inputs and not delivered:
                return
        raise RuntimeError("The simulation did not settle")

    for node in nodes.values():
        node.hello(now().mono_ms)
    settle()
    assert all(core.registry.ready(node, now().mono_ms) for node in nodes)
    set_defaults(db, ObjectSettings(3100, 1200, 700, None, True))
    core.tick(now())
    settle()
    assert all(node.epochs["settings_epoch"] == 1 for node in nodes.values())
    assert all(node.settings and node.settings["notice_mm"] == 3100 for node in nodes.values())
    checks = [
        core.check(object_id, "readiness", now(), "fixture") for object_id in objects.values()
    ]
    settle()
    assert db.execute("SELECT count(*) FROM object_check WHERE state='ready'").fetchone()[0] == 3
    clock.advance(121)
    for node in list(nodes.values())[1:]:
        node.health(now().mono_ms, uptime_s=121, disk_free_bytes=1000, memory_used_bytes=100)
    settle()
    ready = [node for node in nodes if core.registry.ready(node, now().mono_ms)]
    assert ready == ["node-02", "node-03"]
    nodes["node-03"] = NodeEndpoint("node-03", send)
    nodes["node-03"].hello(now().mono_ms)
    settle()
    assert core.registry.ready("node-03", now().mono_ms)
    clock.set_wall_time(clock.wall_time - 3600)
    still_ready = [node for node in nodes if core.registry.ready(node, now().mono_ms)]
    assert still_ready == ready
    db.execute("UPDATE installation SET is_open=1,gate_rev=gate_rev+1 WHERE id=1")
    core.tick(now())
    settle()
    listener = nodes["node-02"]
    listener.request_lease(now().mono_ms)
    settle()
    granted_ms = listener.lease.deadline_ms
    assert listener.lease.can_start(now().mono_ms)
    offline.add("node-02")
    silent_after_ms = None
    for _ in range(80):
        clock.advance(0.1)
        listener.request_lease(now().mono_ms)
        settle()
        if not listener.lease.may_continue(now().mono_ms):
            silent_after_ms = now().mono_ms - (granted_ms - 5000)
            break
    assert silent_after_ms is not None and silent_after_ms <= 5000
    offline.add("node-01")
    unanswered = core.check(objects["node-01"], "readiness", now(), "fixture")
    settle()
    clock.advance(10)
    core.tick(now())
    state = db.execute("SELECT state FROM object_check WHERE id=?", (unanswered,)).fetchone()[0]
    assert state == "expired"
    return {
        "initial_ready": 3,
        "settings_epoch": 1,
        "ready_after_loss": ready,
        "combined_node_restarted": True,
        "check_results": len(checks),
        "ready_after_wall_jump": still_ready,
        "offline_silent_after_ms": silent_after_ms,
        "silent_check": state,
    }


def main() -> None:
    with TemporaryDirectory(prefix="echotrace-bench-") as root:
        db = connect(Path(root) / "hub.db")
        try:
            migrate(db)
            print(json.dumps(bench(db)))
        finally:
            db.close()


if __name__ == "__main__":
    main()
