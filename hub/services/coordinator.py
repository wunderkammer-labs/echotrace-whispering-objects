import sqlite3
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from hub.db.store import mutation
from hub.services import gallery_presence, incident_log, routine_checks, system_evidence
from hub.services.cards import sync_reminder
from hub.services.checks import Checks
from hub.services.clock_state import refresh_clock
from hub.services.device_log import write as log_device
from hub.services.diagnostics import Diagnostics, log_health
from hub.services.event_sink import EventRefused, EventSink
from hub.services.exhibit import Exhibit
from hub.services.issues import Issues
from hub.services.pairing import receive as pairing_receive
from hub.services.registry import Registry
from hub.services.revocations import pending, reconciled
from hub.services.time import DAY_MS, HOUR_MS, MINUTE_MS, Moment
from hub.services.visits import installation
from shared.incidents import RECORDER, record
from shared.mqtt_topics import (
    NODE_CHANNELS,
    REFUSED_MS,
    Envelope,
    Scope,
    identifier,
    message,
    named,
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
    recovery_sync: Callable[[Moment], None] = nothing_to_import


INSTRUCTION_MS = 60_000
RECOVERY_SYNC_MS = 2_000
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
        assets: Path | None = None,
    ) -> None:
        self.db = db
        self.exhibit = Exhibit(db, clock_recovery)
        self.registry = Registry(db, boot)
        self.events = EventSink(db, self.registry)
        self.checks = Checks(db, self.registry)
        self.diagnostics = Diagnostics(db, self.registry, started_mono_ms, assets)
        self.issues = Issues(db, self.registry, started_mono_ms)
        self.clock_synchronised = clock_synchronised
        self.upkeep = upkeep
        self.next_minute_ms = started_mono_ms
        self.next_hour_ms = started_mono_ms
        self.next_recovery_ms = started_mono_ms
        self.publish = publish
        self.boot = boot
        self.sequences: dict[str, int] = {}
        self.last_signature: tuple[int, ...] | None = None
        self.sent_revocations: set[str] = set()
        self.permissions: dict[str, tuple[str, str]] = {}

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

    def sync(self, node: str, scope: Scope, now: Moment | None = None) -> None:
        state = self.registry.snapshot(node, self.exhibit.admitting())
        pages_sent = list(pages(state))
        for page in pages_sent:
            self.send(node, "sync", scope, page)
        stamp = now or Moment(
            int(self.db.execute(
                "SELECT coalesce(last_confirmed_ms,0) FROM installation"
            ).fetchone()[0]),
            0,
            self.boot,
            True,
        )
        log_device(
            self.db,
            node,
            "Information",
            "settings_sent",
            f"settings epoch {state.get('settings_epoch')}, "
            f"content epoch {state.get('content_epoch')}",
            stamp,
            node_id=node,
        )

    def take(self, channel: str, payload: bytes, now: Moment, retained: bool = False) -> None:
        try:
            self.receive(channel, payload, now, retained)
        except (ValueError, ConnectionError) as error:
            record(
                "messages", "message_ignored", "refused", error=error, repeats=True,
                topic=channel,
            )

    def receive(self, channel: str, payload: bytes, now: Moment, retained: bool = False) -> None:
        if retained:
            raise ValueError("Retained application messages are forbidden")
        node, kind = parse_topic(channel)
        packet = Envelope.decode(payload)
        if node != packet.producer or kind not in NODE_CHANNELS:
            raise ValueError("Message producer does not match the node’s topic")
        if kind != "events" and packet.kind != kind.replace("/", "."):
            raise ValueError("Message kind does not match its topic")
        if kind == "hello":
            prior = self.db.execute(
                "SELECT boot,connection FROM node_state WHERE node_id=?", (node,),
            ).fetchone()
            scope = self.registry.hello(packet, now)
            event = (
                "node_connected"
                if prior is None
                else "node_restarted"
                if prior["boot"] != packet.boot
                else "node_reconnected"
                if prior["connection"] != scope.connection
                else ""
            )
            if event:
                log_device(
                    self.db, node, "Information", event,
                    f"release {packet.body.get('release', 'unknown')}",
                    now, node_id=node,
                )
            self.sync(node, scope, now)
        elif kind in {"applied", "health"}:
            health = kind == "health"
            prior = self.db.execute(
                "SELECT fault FROM node_state WHERE node_id=?", (node,),
            ).fetchone()
            self.registry.update(packet, now, health)
            current = installation(self.db)
            if packet.body.get("gate_rev") == current["gate_rev"]:
                with mutation(self.db):
                    reconciled(self.db, node)
            if health:
                log_health(self.db, node, packet.body, now)
                fault = packet.body.get("fault", "none")
                if prior is None or prior["fault"] != fault:
                    log_device(
                        self.db, node, "Warning" if fault != "none" else "Information",
                        "node_fault", f"fault {fault}", now, node_id=node,
                    )
                if any(packet.body.get(key) != current[key] for key in EPOCHS):
                    self.sync(node, self.scope_for(node), now)
        elif kind == "lease/request":
            if self.exhibit.clock_recovery:
                return
            admitting = self.exhibit.admitting()
            state = self.registry.bound(packet)
            if admitting and "gallery" in packet.body:
                try:
                    gallery_presence.observe(self.db, packet, state, now)
                except ValueError as error:
                    record(
                        "messages", "gallery_report_ignored", "refused", error=error,
                        repeats=True, node=node,
                    )
            granted = self.registry.lease(packet, now, admitting)
            self.note_permission(node, packet, granted is not None)
            permission = granted or {
                "nonce": identifier(packet.body.get("nonce")), "valid_ms": REFUSED_MS,
            }
            self.send(node, "lease/reply", self.scope_for(node), permission, qos=0)
        elif kind == "events":
            self.acknowledge_event(node, packet, now)
        elif kind == "diagnostics":
            self.store_records(node, packet, now)
        elif kind == "test/result":
            taken = self.checks.check_result(packet, now.mono_ms)
            result = packet.body.get("result")
            record(
                "check", "check_result",
                "ignored" if not taken else "failed" if result == "failed" else "ok",
                attempt=str(packet.body.get("check_id")), node=node, result=result,
            )
        elif kind == "pairing/result":
            state = self.registry.bound(packet)
            if node not in self.mystery_readers():
                raise ValueError("Only the assigned Mystery reader can register tags")
            attempt = packet.body.get("id")
            pairing_receive(
                self.db,
                identifier(attempt) if attempt is not None else None,
                named(packet.body.get("tag")),
                now,
                state["object_id"],
            )
        else:
            self.registry.bound(packet)

    def note_permission(self, node: str, request: Envelope, granted: bool) -> None:
        reason = "" if granted else self.registry.refusals.get(node, "")
        current = ("granted" if granted else "refused", reason)
        if self.permissions.get(node) != current:
            self.permissions[node] = current
            record(
                "permission", "permission", current[0], reason=reason, node=node,
                attempt=str(request.body.get("check_id") or ""),
            )

    def store_records(self, node: str, packet: Envelope, now: Moment) -> None:
        self.registry.bound(packet)
        body: dict[str, object] = {"batch": packet.body.get("batch"), "status": "stored"}
        try:
            if not system_evidence.receive(self.db, node, packet.body, now):
                incident_log.receive(self.db, node, packet.body, now)
        except ValueError as error:
            body.update(status="rejected", reason=str(error))
            record("diagnostics", "batch_refused", "lost", error=error, node=node)
        except sqlite3.Error as error:
            body["status"] = "retry"
            record("diagnostics", "batch_not_saved", "failed", error=error, repeats=True, node=node)
        self.send(node, "diagnostics/ack", self.scope_for(node), body)

    def acknowledge_event(self, node: str, event: Envelope, now: Moment) -> None:
        body: dict[str, object] = {"event_id": event.id, "status": "rejected"}
        failure: Exception | None = None
        try:
            body["status"] = self.events.accept(event, now, self.exhibit.admitting())
        except EventRefused as refusal:
            failure = refusal
            if refusal.reason == "closed" and self.exhibit.clock_recovery:
                body["status"] = "retry"
            else:
                body["reason"] = refusal.reason
        except (ValueError, sqlite3.IntegrityError) as error:
            failure = error
            body["reason"] = "invalid"
        except sqlite3.OperationalError as error:
            failure = error
            body["status"] = "retry"
        status = str(body["status"])
        record(
            "events", "visitor_event", "refused" if status == "rejected" else status,
            reason=str(body.get("reason") or getattr(failure, "reason", "")), error=failure,
            attempt=str(event.body.get("attempt") or event.body.get("placement") or ""),
            node=node, kind=event.kind, event_id=event.id,
            journey=(event.scope or {}).get("journey"), object=event.body.get("object"),
            playback=event.body.get("playback"), version=event.body.get("version"),
            placement=event.body.get("placement"), language=event.body.get("language"),
        )
        self.send(node, "events/ack", self.scope_for(node), body)
        if event.kind == "placement" and body["status"] in ("accepted", "duplicate"):
            self.answer_placement(node, event, now)

    def answer_placement(self, node: str, event: Envelope, now: Moment) -> None:
        placement_id = identifier(event.body.get("placement"))
        row = self.db.execute(
            "SELECT selected_revision_id,selected_kind,selected_language_id,instructed_ms"
            " FROM placement_fact"
            " WHERE id=? AND node_id=? AND removed_ms IS NULL AND outcome IS NULL",
            (placement_id, node),
        ).fetchone()
        if row is None or row["selected_revision_id"] is None:
            saved = self.db.execute(
                "SELECT outcome,removed_ms FROM placement_fact WHERE id=? AND node_id=?",
                (placement_id, node),
            ).fetchone()
            self.note_answer(
                node, placement_id,
                "nothing_to_play" if saved is None or saved["outcome"] == "silent"
                else "token_removed" if saved["removed_ms"] is not None else "already_answered",
            )
            return
        remaining = INSTRUCTION_MS - max(0, now.wall_ms - row["instructed_ms"])
        if remaining <= 0:
            self.note_answer(node, placement_id, "answer_too_late")
            return
        record(
            "placement", "placement_answer", "ok", attempt=placement_id, node=node,
            kind=row["selected_kind"], version=row["selected_revision_id"],
            language=row["selected_language_id"],
        )
        self.send(
            node,
            "command/placement",
            self.scope_for(node),
            {
                "id": placement_id,
                "kind": row["selected_kind"],
                "revision": row["selected_revision_id"],
                "language": row["selected_language_id"],
                "valid_ms": remaining,
            },
        )

    def note_answer(self, node: str, placement: str, reason: str) -> None:
        record(
            "placement", "placement_answer", "refused", reason=reason, attempt=placement, node=node,
        )

    def tick(self, now: Moment) -> None:
        self.checks.expire_checks(now.mono_ms)
        self.tick_routines(now)
        self.dispatch_staff_tests(now)
        state = installation(self.db)
        with mutation(self.db):
            self.db.execute(
                "UPDATE placement_fact SET removed_ms=? WHERE removed_ms IS NULL"
                " AND NOT EXISTS (SELECT 1 FROM node_state s WHERE s.node_id=placement_fact.node_id"
                " AND s.hub_boot=? AND s.permit_until_ms>? AND coalesce(s.fault,'none')='none')",
                (now.wall_ms, self.boot, now.mono_ms),
            )
            notices = pending(self.db, now)
        self.sent_revocations.intersection_update(notice[0] for notice in notices)
        for notice, node, body in notices:
            if notice not in self.sent_revocations:
                try:
                    scope = self.scope_for(node)
                except ValueError as error:
                    record(
                        "messages", "revocation_waiting", "refused", error=error, repeats=True,
                        node=node,
                    )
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
            self.sync(node, scope, now)

    def send_pairing_requests(self, now: Moment) -> None:
        attempt = self.db.execute(
            "SELECT id,expires_wall_ms,sent_wall_ms FROM pairing_attempt"
            " WHERE tag IS NULL AND expires_wall_ms>? ORDER BY requested_wall_ms,rowid LIMIT 1",
            (now.wall_ms,),
        ).fetchone()
        if attempt is None:
            return
        if attempt["sent_wall_ms"] is not None and now.wall_ms - attempt["sent_wall_ms"] < 2000:
            return
        for reader in self.mystery_readers():
            try:
                scope = self.scope_for(reader)
            except ValueError as error:
                record(
                    "pairing", "reader_unavailable", "failed", error=error, repeats=True,
                    node=reader, attempt=attempt["id"],
                )
                continue
            self.send(reader, "pairing/request", scope, {
                "id": attempt["id"],
                "valid_ms": min(60_000, attempt["expires_wall_ms"] - now.wall_ms),
            })
            self.db.execute(
                "UPDATE pairing_attempt SET sent_wall_ms=? WHERE id=?",
                (now.wall_ms, attempt["id"]),
            )

    def mystery_readers(self) -> list[str]:
        rows = self.db.execute(
            "SELECT a.node_id FROM object_node a JOIN object o ON o.id=a.object_id"
            " JOIN node n ON n.id=a.node_id AND n.revoked=0"
            " WHERE o.role='mystery' AND o.removed_ms IS NULL AND o.story_id=?",
            (installation(self.db)["story_id"],),
        ).fetchall()
        return [str(row[0]) for row in rows]

    def maintain(self, now: Moment) -> None:
        if now.mono_ms >= self.next_recovery_ms:
            self.next_recovery_ms = now.mono_ms + RECOVERY_SYNC_MS
            self.upkeep.recovery_sync(now)
        if now.mono_ms >= self.next_minute_ms:
            self.next_minute_ms = now.mono_ms + MINUTE_MS
            if not self.exhibit.clock_recovery:
                synchronised = self.clock_synchronised()
                with mutation(self.db):
                    refresh_clock(self.db, now, synchronised)
            self.upkeep.import_audit(now)
            sync_reminder(self.db, now)
            self.diagnostics.prune_receipts(now)
            self.db.execute(
                "DELETE FROM staff_test WHERE requested_wall_ms<?", (now.wall_ms - DAY_MS,)
            )
            self.db.execute("PRAGMA wal_checkpoint(PASSIVE)")
        if now.mono_ms >= self.next_hour_ms:
            self.next_hour_ms = now.mono_ms + HOUR_MS
            self.diagnostics.rotate_logs(now)
            incident_log.rotate(self.db, now, RECORDER)
            system_evidence.rotate(self.db, now, RECORDER)
            self.upkeep.renew()
            self.diagnostics.certificate_expiry_ms = self.upkeep.certificate_expiry()

    def tick_routines(self, now: Moment) -> None:
        routine_checks.tick(self.db, now, self.exhibit.clock_recovery, self.check)

    def check(
        self, object_id: str, purpose: str, now: Moment, batch_id: str,
        deadline_ms: int | None = None,
    ) -> str:
        try:
            self.exhibit.require_running()
            check_id = self.checks.new_check(
                object_id, purpose, now.mono_ms, batch_id, deadline_ms=deadline_ms,
            )
        except ValueError as error:
            record(
                "check", "check_not_sent", "failed", error=error, object=object_id,
                purpose=purpose, batch=batch_id,
            )
            raise
        node = str(
            self.db.execute(
                "SELECT node_id FROM object_check WHERE id=?",
                (check_id,),
            ).fetchone()[0]
        )
        body: dict[str, object] = {
            "check_id": check_id,
            "intent": purpose,
            "object": object_id,
            "valid_ms": 10_000 if deadline_ms is None else deadline_ms - now.mono_ms,
        }
        if purpose == "audible":
            recording = self.db.execute(
                "SELECT c.id FROM content_revision c JOIN story s ON s.id=c.story_id"
                " JOIN object o ON o.id=c.object_id WHERE o.id=? AND o.removed_ms IS NULL"
                " AND c.purpose=CASE o.role WHEN 'mystery' THEN 'conclusion' ELSE 'whisper' END"
                " AND c.current=1 AND c.audio_digest IS NOT NULL"
                " AND c.language_id=s.main_language_id",
                (object_id,),
            ).fetchone()
            if recording is not None:
                body["version"] = recording["id"]
        self.send(node, "command/test", self.scope_for(node), body)
        record(
            "check", "check_sent", "ok", attempt=check_id, node=node, object=object_id,
            purpose=purpose, batch=batch_id, version=body.get("version"),
        )
        return check_id

    def dispatch_staff_tests(self, now: Moment) -> None:
        rows = self.db.execute(
            "SELECT id, object_id, intent FROM staff_test WHERE dispatched_wall_ms IS NULL"
            " ORDER BY requested_wall_ms, rowid LIMIT 5"
        ).fetchall()
        for row in rows:
            check_id = None
            try:
                check_id = self.check(row["object_id"], row["intent"], now, str(row["id"]))
            except ValueError:
                pass
            with mutation(self.db):
                self.db.execute(
                    "UPDATE staff_test SET dispatched_wall_ms=?, check_id=? WHERE id=?",
                    (now.wall_ms, check_id, row["id"]),
                )
