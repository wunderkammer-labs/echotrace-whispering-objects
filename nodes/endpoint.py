from collections.abc import Callable
from dataclasses import asdict
from uuid import uuid4

from nodes.event_queue import Events
from nodes.lease import PlaybackLease
from shared.mqtt_topics import (
    HUB_CHANNELS,
    Envelope,
    Scope,
    fields,
    identifier,
    integer,
    message,
    parse_topic,
    stream,
    topic,
)
from shared.snapshot_pages import SnapshotReader


class NodeEndpoint:
    def __init__(self, node_id: str, send: Callable[[str, bytes, int], None]) -> None:
        self.node_id = node_id
        self.send = send
        self.boot = str(uuid4())
        self.sequences: dict[str, int] = {}
        self.nonce = str(uuid4())
        self.lease = PlaybackLease()
        self.object_id: str | None = None
        self.epochs: dict[str, int] = {}
        self.settings: dict[str, object] | None = None
        self.manifest: tuple[dict[str, object], ...] = ()
        self.eligible: set[str] = set()
        self.visits: dict[str, dict[str, object]] = {}
        self.story: str | None = None
        self.verified: list[str] = []
        self.audible: Callable[[str], str] | None = None
        self.last_received: dict[str, int] = {}
        self.connected = False
        self.last_hub_ms = 0
        self.events = Events(lambda data: self.send(topic(self.node_id, "events"), data, 1))
        self.snapshots = SnapshotReader()

    def hello(self, now_ms: int) -> None:
        self.nonce = str(uuid4())
        self.lease.disconnect()
        self.connected = True
        self.last_received = {}
        self.last_hub_ms = now_ms
        self.snapshots = SnapshotReader()
        self.visits = {}
        self.manifest = ()
        self.settings = None
        self.eligible = set()
        self.object_id = None
        self.story = None
        self.verified = []
        self.publish(
            "hello",
            {
                "versions": [1],
                "nonce": self.nonce,
                "release": "2.0.0",
                "clock_ms": now_ms,
            },
            scope=None,
        )

    def publish(
        self,
        channel: str,
        body: dict[str, object],
        *,
        scope: Scope | None,
        qos: int = 1,
    ) -> None:
        packet = message(
            self.node_id,
            self.boot,
            self.next_sequence(stream(channel)),
            channel.replace("/", "."),
            asdict(scope) if scope else None,
            body,
        )
        self.send(topic(self.node_id, channel), packet.encode(), qos)

    def receive(self, path: str, encoded: bytes, now_ms: int, retained: bool = False) -> None:
        node, channel = parse_topic(path)
        frame = Envelope.decode(encoded)
        if retained or node != self.node_id or channel not in HUB_CHANNELS:
            return
        if frame.producer != "hub" or frame.scope is None or frame.v != 1:
            return
        if frame.kind != channel.replace("/", "."):
            return
        scope = Scope.parse(frame.scope)
        if scope.connection != self.nonce or scope.hub_boot != frame.boot:
            return
        if frame.seq <= self.last_received.get(stream(channel), 0):
            return
        if channel == "sync":
            snapshot = self.snapshots.accept(frame.body)
            if snapshot is not None:
                self.sync(scope, snapshot)
        elif scope != self.lease.scope:
            return
        elif channel == "command/revoke":
            self.lease.revoke(
                integer(frame.body.get("gate_rev")), integer(frame.body.get("eligibility_epoch"))
            )
            self.eligible.clear()
        elif channel == "lease/reply":
            self.lease.accept(scope, frame.body, now_ms)
        elif channel == "command/test":
            self.check(scope, frame.body)
        elif channel == "events/ack":
            self.events.acknowledge(frame.body)
        self.last_received[stream(channel)] = frame.seq
        self.last_hub_ms = now_ms

    def sync(self, scope: Scope, body: dict[str, object]) -> None:
        fields_used = ("gate_rev", "eligibility_epoch", "settings_epoch", "content_epoch")
        epochs = {key: integer(body.get(key)) for key in fields_used}
        visits = body.get("eligible_visits")
        if not isinstance(visits, list):
            raise ValueError("Expected eligible visit list")
        self.eligible = {identifier(fields(visit).get("journey")) for visit in visits}
        self.visits = {}
        for visit in visits:
            row = fields(visit)
            key = row.get("beacon") or row.get("tag")
            if isinstance(key, str):
                self.visits[key] = row
        self.object_id = identifier(body["object"]) if body.get("object") is not None else None
        self.story = (
            identifier(body["story"]) if body.get("story") is not None else None
        )
        manifest = body.get("manifest")
        if not isinstance(manifest, list):
            raise ValueError("Expected a content manifest")
        self.manifest = tuple(fields(row) for row in manifest)
        self.settings = fields(body["settings"]) if body.get("settings") is not None else None
        self.epochs = epochs
        self.lease.sync(scope, epochs["gate_rev"], epochs["eligibility_epoch"])
        self.publish("applied", {**epochs, "content": sorted(self.verified)}, scope=scope)

    def check(self, scope: Scope, body: dict[str, object]) -> None:
        if body.get("object") != self.object_id:
            return
        intent = body.get("intent")
        if intent == "readiness":
            result = "ready"
        else:
            result = self.audible(self.object_id or "") if self.audible else "failed"
        self.publish(
            "test/result",
            {
                "check_id": identifier(body.get("check_id")),
                "result": result,
            },
            scope=scope,
        )

    def next_sequence(self, name: str) -> int:
        self.sequences[name] = self.sequences.get(name, 0) + 1
        return self.sequences[name]

    def health(
        self,
        now_ms: int,
        *,
        uptime_s: int,
        disk_free_bytes: int,
        memory_used_bytes: int,
        temp_mc: int | None = None,
        fault: str = "none",
    ) -> None:
        if self.lease.scope is not None:
            self.publish(
                "health",
                {
                    **self.epochs,
                    "clock_ms": now_ms,
                    "uptime_s": uptime_s,
                    "disk_free_bytes": disk_free_bytes,
                    "memory_used_bytes": memory_used_bytes,
                    "temp_mc": temp_mc,
                    "fault": fault,
                },
                scope=self.lease.scope,
                qos=0,
            )

    def request_lease(self, now_ms: int) -> None:
        if self.lease.connected and self.lease.scope:
            self.publish("lease/request", self.lease.request(now_ms), scope=self.lease.scope, qos=0)

    def queue_event(
        self,
        kind: str,
        scope: dict[str, object],
        body: dict[str, object],
        now_ms: int,
    ) -> None:
        connection = self.lease.scope
        if connection is None or not self.lease.connected:
            raise ValueError("The node has not reconciled")
        self.events.add(
            message(
                self.node_id,
                self.boot,
                self.next_sequence("events"),
                kind,
                {**scope, **asdict(connection)},
                body,
            ),
            now_ms,
        )

    def may_continue(self, journey: str, now_ms: int) -> bool:
        return journey in self.eligible and self.lease.may_continue(now_ms)

    def may_start(self, journey: str, now_ms: int) -> bool:
        return journey in self.eligible and self.lease.can_start(now_ms)
