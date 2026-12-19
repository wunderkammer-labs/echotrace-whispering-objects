import sqlite3

from hub.db.store import mutation
from hub.services.device_log import write as log_device
from hub.services.playback_facts import (
    PLAY_STARTED,
    begin_playback,
    continue_playback,
    mark_object,
    placement,
)
from hub.services.registry import Registry
from hub.services.time import Moment
from hub.services.visits import digest_request, installation, record
from shared.mqtt_topics import Envelope, identifier, integer

RETRY_MS = 30_000
EARLY_MS = 500
PERMIT_EARLY_MS = 500
RECEIPT_MS = 120_000
REASONS = frozenset(
    {"conflict", "closed", "stale_scope", "stale", "no_visit", "no_permission", "outside_window"}
)


class EventRefused(ValueError):
    def __init__(self, reason: str, explanation: str) -> None:
        if reason not in REASONS:
            raise AssertionError(reason)
        super().__init__(explanation)
        self.reason = reason


class EventSink:
    def __init__(self, db: sqlite3.Connection, registry: Registry) -> None:
        self.db = db
        self.registry = registry

    def accept(self, event: Envelope, received: Moment, admitting: bool) -> str:
        checksum = digest_request((event.kind, event.scope, event.body, event.boot, event.seq))
        with mutation(self.db):
            receipt = self.db.execute(
                "SELECT r.payload_digest FROM ingest_receipt r JOIN node n ON n.id=r.producer"
                " WHERE r.producer=? AND r.event_id=? AND n.revoked=0",
                (event.producer, event.id),
            ).fetchone()
            if receipt is not None:
                if receipt["payload_digest"] == checksum:
                    return "duplicate"
                raise EventRefused("conflict", "Event ID is already bound to different input")
            if not admitting:
                raise EventRefused("closed", "The exhibit is closed or paused")
            try:
                state = self.registry.bound(event)
            except ValueError as error:
                raise EventRefused("stale_scope", str(error)) from error
            current = installation(self.db)
            scope = event.scope or {}
            if (
                scope.get("gate_rev") != current["gate_rev"]
                or scope.get("story") != (current["story_id"])
                or event.seq <= state["event_seq"]
            ):
                raise EventRefused("stale", "Stale event ordering or exhibit identity")
            context = self.db.execute(
                """
                SELECT a.journey_id AS journey,a.language_id,o.id AS object_id,o.story_id,
                       o.role,o.name,o.location,n.node_id
                FROM active_visit a JOIN token t ON t.id=a.token_id AND t.state='out'
                JOIN journey j ON j.id=a.journey_id
                JOIN object o ON o.story_id=j.story_id AND o.removed_ms IS NULL
                JOIN object_node n ON n.object_id=o.id
                WHERE a.journey_id=? AND a.generation=? AND o.id=? AND n.node_id=?
                """,
                (
                    identifier(scope.get("journey")),
                    integer(scope.get("generation")),
                    identifier(event.body.get("object")),
                    event.producer,
                ),
            ).fetchone()
            if context is None or context["story_id"] != current["story_id"]:
                raise EventRefused("no_visit", "No matching current journey and assigned object")
            occurred = self.occurrence(event.body.get("occurrence_ms"), state, received)
            permit_from = state["permit_from_ms"]
            if (
                state["permit_gate"] != current["gate_rev"]
                or permit_from is None
                or not (
                    permit_from - PERMIT_EARLY_MS
                    <= occurred.mono_ms
                    < state["permit_until_ms"]
                )
            ):
                raise EventRefused("no_permission", "Event has no matching playback permission")
            self.project(event, context, occurred, received, current["timezone"])
            self.db.execute(
                "INSERT INTO ingest_receipt VALUES (?,?,?,?,?)",
                (event.producer, event.id, checksum, received.boot, received.mono_ms + RECEIPT_MS),
            )
            self.db.execute(
                "UPDATE node_state SET event_seq=? WHERE node_id=?",
                (event.seq, event.producer),
            )
            log_device(
                self.db,
                event.producer,
                "Information",
                event.kind,
                f"object {context['object_id']} journey {context['journey']}",
                received,
                node_id=event.producer,
            )
            return "accepted"

    @staticmethod
    def occurrence(value: object, state: sqlite3.Row, received: Moment) -> Moment:
        node_ms = integer(value)
        projected = state["sync_hub_ms"] + node_ms - state["sync_node_ms"]
        delay = received.mono_ms - projected
        if node_ms < state["anchor_node_ms"] or not -EARLY_MS <= delay <= RETRY_MS:
            raise EventRefused("outside_window", "Event is outside the expected receipt window")
        occurred = min(projected, received.mono_ms)
        return Moment(
            received.wall_ms - (received.mono_ms - occurred),
            occurred,
            received.boot,
            received.confirmed,
        )

    def project(
        self,
        event: Envelope,
        context: sqlite3.Row,
        now: Moment,
        received: Moment,
        timezone: str,
    ) -> None:
        language = event.body.get("language")
        record(
            self.db,
            event.id,
            event.kind,
            context["story_id"],
            now,
            received,
            timezone,
            context["journey"],
            context["object_id"],
            identifier(language) if language else None,
        )
        if event.kind == "notice" and context["role"] == "whisper":
            mark_object(self.db, context, "noticed")
        elif event.kind in PLAY_STARTED:
            begin_playback(self.db, context, event.body, now, PLAY_STARTED[event.kind])
        elif event.kind in {"placement", "removal"}:
            placement(self.db, context, event.body, now, event.kind == "removal")
        elif event.kind in {"whisper.heard", "playback.late_arrival", "playback.ended"}:
            continue_playback(self.db, context, event.body, now, event.id, event.kind)
        else:
            raise ValueError("Unknown visitor event")
