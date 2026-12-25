from collections.abc import Callable
from dataclasses import asdict, dataclass
from uuid import uuid4

from hub import __version__
from nodes.event_queue import Events
from nodes.lease import PlaybackLease
from nodes.sound import Playback
from shared.incidents import record
from shared.mqtt_topics import (
    HUB_CHANNELS,
    PLACEMENT_KINDS,
    Envelope,
    Scope,
    fields,
    identifier,
    integer,
    message,
    named,
    parse_topic,
    stream,
    topic,
)
from shared.snapshot_pages import SnapshotReader


@dataclass
class AudibleCheck:
    id: str
    version: str | None
    deadline_ms: int
    output: Playback | None = None
    playing: bool = False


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
        self.audible: Callable[[str, str | None], Playback | None] | None = None
        self.active_check: AudibleCheck | None = None
        self.gallery_samples: Callable[[int], list[dict[str, object]]] | None = None
        self.gallery_reset: Callable[[], None] | None = None
        self.gallery_cursor = 0
        self.exhibit_open = False
        self.pairing: tuple[str, int] | None = None
        self.last_tag: str | None = None
        self.unclaimed = False
        self.role: str | None = None
        self.on_placement: Callable[[dict[str, object]], None] | None = None
        self.on_records: Callable[[dict[str, object]], None] | None = None
        self.permission: bool | None = None
        self.last_received: dict[str, int] = {}
        self.connected = False
        self.last_hub_ms = 0
        self.events = Events(lambda data: self.send(topic(self.node_id, "events"), data, 1))
        self.snapshots = SnapshotReader()

    def hello(self, now_ms: int) -> None:
        self.nonce = str(uuid4())
        if self.gallery_reset is not None:
            self.gallery_reset()
        self.cancel_check()
        self.lease.disconnect()
        self.pairing = None
        self.last_tag = None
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
        self.exhibit_open = False
        self.gallery_cursor = 0
        self.verified = []
        body: dict[str, object] = {
            "versions": [1],
            "nonce": self.nonce,
            "release": __version__,
            "clock_ms": now_ms,
        }
        if self.role is not None:
            body["role"] = self.role
        self.publish("hello", body, scope=None)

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
            record(
                "messages", "hub_message_ignored", "refused", reason="earlier_connection",
                repeats=True, channel=channel,
            )
            return
        if frame.seq <= self.last_received.get(stream(channel), 0):
            return
        if channel == "sync":
            snapshot = self.snapshots.accept(frame.body)
            if snapshot is not None:
                self.sync(scope, snapshot)
        elif scope != self.lease.scope or not self.lease.connected:
            return
        elif channel == "command/placement" and self.role == "mystery":
            self.placement(frame.body)
        elif channel == "pairing/request" and self.role == "mystery":
            if self.unclaimed:
                self.last_tag = None
            self.pairing = (
                identifier(frame.body.get("id")),
                now_ms + integer(frame.body.get("valid_ms"), minimum=1, maximum=60_000),
            )
        elif channel == "command/revoke":
            self.lease.revoke(
                integer(frame.body.get("gate_rev")), integer(frame.body.get("eligibility_epoch"))
            )
            self.eligible.clear()
            self.exhibit_open = False
            record("permission", "permission_withdrawn", "ok", gate_rev=frame.body.get("gate_rev"))
            if self.gallery_reset is not None:
                self.gallery_reset()
        elif channel == "lease/reply":
            granted = self.lease.accept(scope, frame.body, now_ms)
            if granted != self.permission:
                self.permission = granted
                record("permission", "permission_reply", "granted" if granted else "refused",
                       valid_ms=frame.body.get("valid_ms"))
        elif channel == "command/test":
            self.check(frame.body, now_ms)
        elif channel == "events/ack":
            self.events.acknowledge(frame.body)
        elif channel == "diagnostics/ack" and self.on_records is not None:
            self.on_records(frame.body)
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
        self.exhibit_open = body.get("exhibit") == "open"
        if not self.exhibit_open and self.gallery_reset is not None:
            self.gallery_reset()
        self.lease.sync(scope, epochs["gate_rev"], epochs["eligibility_epoch"])
        record(
            "messages", "settings_received", "ok", more=epochs, exhibit=body.get("exhibit"),
            object=self.object_id, recordings=len(self.manifest), visits=len(self.visits),
        )
        self.publish("applied", {**epochs, "content": sorted(self.verified)}, scope=scope)

    def check(self, body: dict[str, object], now_ms: int) -> None:
        if not self.object_id or body.get("object") != self.object_id:
            record(
                "check", "check_ignored", "refused", reason="other_object",
                attempt=str(body.get("check_id")), object=body.get("object"),
            )
            return
        key = identifier(body.get("check_id"))
        if body.get("intent") == "readiness":
            self.result(key, "ready")
        elif body.get("intent") == "audible":
            if self.active_check and self.active_check.id == key:
                return
            duration = integer(body.get("valid_ms"), minimum=1, maximum=10_000)
            version = identifier(body["version"]) if "version" in body else None
            self.cancel_check("replaced")
            self.active_check = AudibleCheck(key, version, now_ms + duration)
            self.request_lease(now_ms)

    def result(self, key: str, outcome: str, reason: str = "") -> None:
        record(
            "check", "check_started" if outcome == "playing" else "check_finished",
            "failed" if outcome == "failed" else "ok", reason=reason, attempt=key,
        )
        self.publish(
            "test/result", {"check_id": key, "result": outcome}, scope=self.lease.scope
        )

    def cancel_check(self, reason: str = "connection_lost") -> None:
        if self.active_check and reason:
            record("check", "check_cancelled", "failed", reason=reason,
                   attempt=self.active_check.id)
        if self.active_check and self.active_check.output:
            self.active_check.output.cancelled = True
        self.active_check = None

    def tick_check(self, now_ms: int) -> None:
        check = self.active_check
        if check is None:
            return
        if not self.lease.connected:
            self.cancel_check()
            return
        permitted = self.lease.can_start(now_ms, check.id)
        if not check.playing and now_ms >= check.deadline_ms:
            self.cancel_check("")
            self.result(check.id, "failed", "not_started" if permitted else "no_permission")
            return
        if check.output is None:
            if not permitted:
                return
            if self.audible and self.object_id:
                check.output = self.audible(self.object_id, check.version)
        output = check.output
        if not permitted or output is None or output.failed:
            self.cancel_check("")
            self.result(
                check.id, "failed", "permission_lost" if not permitted
                else "nothing_to_play" if output is None else "audio_failed",
            )
            return
        if not check.playing and output.started_ms is not None:
            self.result(check.id, "playing")
            check.playing = True
        if check.playing and output.finished:
            self.active_check = None
            self.result(check.id, "played")

    def read_tag(self, tag: str | None, now_ms: int) -> None:
        if self.role != "mystery" or not self.lease.connected or self.lease.scope is None:
            return
        if tag is None:
            self.last_tag = None
            return
        if tag == self.last_tag or tag in self.visits:
            return
        body: dict[str, object] = {"tag": named(tag)}
        if self.pairing is not None and now_ms < self.pairing[1]:
            body["id"] = self.pairing[0]
        self.publish("pairing/result", body, scope=self.lease.scope)
        self.unclaimed = "id" not in body
        self.last_tag = tag
        self.pairing = None

    def placement(self, body: dict[str, object]) -> None:
        kind = named(body.get("kind"), maximum=16)
        if kind not in PLACEMENT_KINDS:
            raise ValueError("Unknown placement kind")
        valid_ms = integer(body.get("valid_ms"), minimum=1, maximum=60_000)
        placement_id = identifier(body.get("id"))
        instruction = {
            "id": placement_id,
            "kind": kind,
            "revision": identifier(body.get("revision")),
            "language": identifier(body.get("language")),
            "valid_ms": valid_ms,
        }
        if self.on_placement is not None:
            self.on_placement(instruction)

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
            check_id = self.active_check.id if self.active_check else None
            body = self.lease.request(now_ms, check_id)
            if self.exhibit_open and self.gallery_samples is not None:
                samples = self.gallery_samples(now_ms)
                if len(samples) > 128:
                    at = self.gallery_cursor % len(samples)
                    samples = (samples[at:] + samples[:at])[:128]
                    self.gallery_cursor += 128
                body["gallery"] = samples
            self.publish("lease/request", body, scope=self.lease.scope, qos=0)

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

    def refusal(self, journey: str) -> str:
        if not self.connected or not self.lease.connected:
            return "not_connected"
        if not self.exhibit_open:
            return "exhibit_closed"
        if journey not in self.eligible:
            return "visit_not_current"
        return "no_permission"

    def may_continue(self, journey: str, now_ms: int) -> bool:
        return journey in self.eligible and self.lease.may_continue(now_ms)

    def may_start(self, journey: str, now_ms: int) -> bool:
        return journey in self.eligible and self.lease.can_start(now_ms)
