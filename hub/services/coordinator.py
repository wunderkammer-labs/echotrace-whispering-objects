import sqlite3
from collections.abc import Callable
from dataclasses import asdict, dataclass

from hub.db.store import mutation
from hub.services.checks import Checks
from hub.services.clock_state import refresh_clock
from hub.services.diagnostics import Diagnostics, log_health
from hub.services.event_sink import EventRefused, EventSink
from hub.services.exhibit import Exhibit
from hub.services.issues import Issues
from hub.services.pairing import receive as pairing_receive
from hub.services.registry import Registry
from hub.services.revocations import pending, reconciled
from hub.services.time import Moment
from hub.services.visits import installation
from shared.mqtt_topics import (
    NODE_CHANNELS,
    Envelope,
    Scope,
    message,
    parse_topic,
    stream,
    topic,
)
from shared.snapshot_pages import pages

Publish = Callable[[str, bytes, int], None]


def nothing_to_import(now: Moment) -> None:
    return None


@dataclass(frozen=True)
class Upkeep:
    import_audit: Callable[[Moment], None] = nothing_to_import
    renew: Callable[[], object] = lambda: None
    certificate_expiry: Callable[[], int | None] = lambda: None


MINUTE_MS = 60_000
HOUR_MS = 3_600_000
EPOCHS = ("settings_epoch", "content_epoch", "gate_rev", "eligibility_epoch")


class Coordinator:
    def __init__(
        self,
        db: sqlite3.Connection,
        boot: str,
        publish: Publish,
        clock_recovery: bool = False,
        started_mono_ms: int = 0,
        clock_synchronised: Callable[[], bool] = lambda: False,
        upkeep: Upkeep = Upkeep(),
    ) -> None:
        self.db = db
        self.exhibit = Exhibit(db, clock_recovery)
        self.registry = Registry(db, boot)
        self.events = EventSink(db, self.registry)
        self.checks = Checks(db, self.registry)
        self.diagnostics = Diagnostics(db, self.registry, started_mono_ms)
        self.issues = Issues(db, self.registry, started_mono_ms)
        self.clock_synchronised = clock_synchronised
        self.upkeep = upkeep
        self.next_minute_ms = started_mono_ms
        self.next_hour_ms = started_mono_ms
        self.publish = publish
        self.boot = boot
        self.sequences: dict[str, int] = {}
        self.last_signature: tuple[int, ...] | None = None
        self.sent_revocations: set[str] = set()

    def send(
        self,
        node: str,
        channel: str,
        scope: Scope,
        body: dict[str, object],
        qos: int = 1,
    ) -> None:
        name = stream(channel)
        self.sequences[name] = self.sequences.get(name, 0) + 1
        outgoing = message(
            "hub", self.boot, self.sequences[name], channel.replace("/", "."), asdict(scope), body
        )
        self.publish(topic(node, channel), outgoing.encode(), qos)

    def scope_for(self, node: str) -> Scope:
        state = self.db.execute(
            "SELECT connection FROM node_state WHERE node_id=? AND hub_boot=?",
            (node, self.boot),
        ).fetchone()
        if state is None:
            raise ValueError("Node needs a new connection")
        return Scope(installation(self.db)["recovery_id"], state["connection"], self.boot)

    def sync(self, node: str, scope: Scope) -> None:
        for page in pages(self.registry.snapshot(node, self.exhibit.admitting())):
            self.send(node, "sync", scope, page)

    def receive(self, channel: str, payload: bytes, now: Moment, retained: bool = False) -> None:
        if retained:
            raise ValueError("Retained application messages are forbidden")
        node, kind = parse_topic(channel)
        packet = Envelope.decode(payload)
        if node != packet.producer or kind not in NODE_CHANNELS:
            raise ValueError("Message producer does not match the node's topic")
        if kind not in {"events", "pairing/result"} and packet.kind != kind.replace("/", "."):
            raise ValueError("Message kind does not match its topic")
        if kind == "hello":
            scope = self.registry.hello(packet, now)
            self.sync(node, scope)
        elif kind in {"applied", "health"}:
            health = kind == "health"
            self.registry.update(packet, now, health)
            current = installation(self.db)
            if packet.body.get("gate_rev") == current["gate_rev"]:
                with mutation(self.db):
                    reconciled(self.db, node)
            if health:
                log_health(self.db, node, packet.body, now)
                if any(packet.body.get(key) != current[key] for key in EPOCHS):
                    self.sync(node, self.scope_for(node))
        elif kind == "lease/request":
            if self.exhibit.clock_recovery:
                return
            permission = self.registry.lease(packet, now, self.exhibit.admitting())
            if permission is not None:
                self.send(node, "lease/reply", self.scope_for(node), permission, qos=0)
        elif kind == "events":
            self.acknowledge_event(node, packet, now)
        elif kind == "test/result":
            self.checks.check_result(packet, now.mono_ms)
        elif kind == "pairing/result":
            tag = packet.body.get("tag")
            attempt = packet.body.get("id")
            if isinstance(tag, str) and tag:
                found = self.db.execute(
                    "SELECT object_id FROM object_node WHERE node_id=?", (node,)
                ).fetchone()
                pairing_receive(
                    self.db,
                    attempt if isinstance(attempt, str) else None,
                    tag,
                    now,
                    found["object_id"] if found else None,
                )
        else:
            self.registry.bound(packet)

    def acknowledge_event(self, node: str, event: Envelope, now: Moment) -> None:
        body: dict[str, object] = {"event_id": event.id, "status": "rejected"}
        try:
            body["status"] = self.events.accept(event, now, self.exhibit.admitting())
        except EventRefused as refusal:
            if refusal.reason == "closed" and self.exhibit.clock_recovery:
                body["status"] = "retry"
            else:
                body["reason"] = refusal.reason
        except (ValueError, sqlite3.IntegrityError):
            body["reason"] = "invalid"
        except sqlite3.OperationalError:
            body["status"] = "retry"
        self.send(node, "events/ack", self.scope_for(node), body)

    def tick(self, now: Moment) -> None:
        self.checks.expire_checks(now.mono_ms)
        state = installation(self.db)
        with mutation(self.db):
            notices = pending(self.db, now)
        self.sent_revocations.intersection_update(notice[0] for notice in notices)
        for notice, node, body in notices:
            if notice not in self.sent_revocations:
                try:
                    scope = self.scope_for(node)
                except ValueError:
                    continue
                self.send(node, "command/revoke", scope, body)
                self.sent_revocations.add(notice)
        self.send_pairing_requests(now)
        if not self.exhibit.clock_recovery:
            self.diagnostics.observe(now)
            self.issues.observe(now)
        self.maintain(now)
        keys = ("gate_rev", "eligibility_epoch", "settings_epoch", "content_epoch")
        signature = tuple(int(state[key]) for key in keys) + (int(self.exhibit.admitting()),)
        if signature == self.last_signature:
            return
        previous = self.last_signature
        self.last_signature = signature
        nodes = self.db.execute(
            "SELECT s.node_id FROM node_state s JOIN node n ON n.id=s.node_id"
            " WHERE s.hub_boot=? AND n.revoked=0",
            (self.boot,),
        ).fetchall()
        for row in nodes:
            node = row["node_id"]
            scope = self.scope_for(node)
            if previous is not None and (signature[0], signature[-1]) != (
                previous[0],
                previous[-1],
            ):
                self.send(node, "command/revoke", scope, {key: state[key] for key in keys[:2]})
            self.sync(node, scope)

    def send_pairing_requests(self, now: Moment) -> None:
        attempts = self.db.execute(
            "SELECT id FROM pairing_attempt WHERE sent_wall_ms IS NULL AND expires_wall_ms>?"
            " ORDER BY requested_wall_ms",
            (now.wall_ms,),
        ).fetchall()
        if not attempts:
            return
        readers = self.db.execute(
            "SELECT id FROM node WHERE revoked=0 AND role IN ('mystery','combined')"
        ).fetchall()
        for attempt in attempts:
            for reader in readers:
                try:
                    scope = self.scope_for(reader["id"])
                except ValueError:
                    continue
                self.send(reader["id"], "pairing/request", scope, {"id": attempt["id"]})
            self.db.execute(
                "UPDATE pairing_attempt SET sent_wall_ms=? WHERE id=?",
                (now.wall_ms, attempt["id"]),
            )

    def maintain(self, now: Moment) -> None:
        if now.mono_ms >= self.next_minute_ms:
            self.next_minute_ms = now.mono_ms + MINUTE_MS
            if not self.exhibit.clock_recovery:
                synchronised = self.clock_synchronised()
                with mutation(self.db):
                    refresh_clock(self.db, now, synchronised)
            self.upkeep.import_audit(now)
            self.diagnostics.prune_receipts(now)
            self.db.execute("PRAGMA wal_checkpoint(PASSIVE)")
        if now.mono_ms >= self.next_hour_ms:
            self.next_hour_ms = now.mono_ms + HOUR_MS
            self.diagnostics.rotate_logs(now)
            self.upkeep.renew()
            self.diagnostics.certificate_expiry_ms = self.upkeep.certificate_expiry()

    def check(self, object_id: str, purpose: str, now: Moment, batch_id: str) -> str:
        self.exhibit.require_running()
        check_id = self.checks.new_check(object_id, purpose, now.mono_ms, batch_id)
        node = str(
            self.db.execute(
                "SELECT node_id FROM object_check WHERE id=?",
                (check_id,),
            ).fetchone()[0]
        )
        self.send(
            node,
            "command/test",
            self.scope_for(node),
            {
                "check_id": check_id,
                "intent": purpose,
                "object": object_id,
                "valid_ms": 10_000,
            },
        )
        return check_id
