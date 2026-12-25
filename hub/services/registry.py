import sqlite3
from dataclasses import asdict

from hub.db.store import mutation
from hub.services.settings import object_settings
from hub.services.time import Moment
from hub.services.visits import installation
from shared.mqtt_topics import (
    LEASE_MS,
    ROLES,
    Envelope,
    Scope,
    identifier,
    integer,
    named,
    negotiate,
)

READY_MS = 120_000
EARLY_MS = 500
NOT_APPLIED = {
    "settings_epoch": "settings_not_applied",
    "content_epoch": "content_not_applied",
    "gate_rev": "opening_not_applied",
    "eligibility_epoch": "visits_not_applied",
}
FAULTS = {"none", "audio", "reader", "storage", "sensor", "settings", "unsupported"}


class Registry:
    def __init__(self, db: sqlite3.Connection, hub_boot: str) -> None:
        self.db = db
        self.hub_boot = hub_boot
        self.refusals: dict[str, str] = {}

    def hello(self, request: Envelope, now: Moment) -> Scope:
        if request.scope is not None:
            raise ValueError("Hello has an unbound scope")
        connection = identifier(request.body.get("nonce"))
        version = negotiate(request.body.get("versions"))
        release = named(request.body.get("release"), maximum=48)
        node_time = integer(request.body.get("clock_ms", 0))
        with mutation(self.db):
            node = self.db.execute(
                "SELECT 1 FROM node WHERE id=? AND revoked=0",
                (request.producer,),
            ).fetchone()
            if node is None:
                raise ValueError("Node is unavailable")
            declared = request.body.get("role", "whisper")
            if not isinstance(declared, str) or declared not in ROLES:
                raise ValueError("Unknown node role")
            assigned = self.db.execute(
                "SELECT o.role FROM object_node a JOIN object o ON o.id=a.object_id"
                " WHERE a.node_id=? AND o.removed_ms IS NULL",
                (request.producer,),
            ).fetchone()
            if assigned is not None and declared != assigned["role"]:
                raise ValueError("Node role does not match its assignment")
            scope = Scope(installation(self.db)["recovery_id"], connection, self.hub_boot)
            current = self.db.execute(
                "SELECT boot,connection,hub_boot,hello_seq,fault FROM node_state WHERE node_id=?",
                (request.producer,),
            ).fetchone()
            if current is not None and tuple(current)[:3] == (
                request.boot,
                connection,
                self.hub_boot,
            ):
                return scope
            if (
                current is not None
                and current["boot"] == request.boot
                and current["hub_boot"] == self.hub_boot
                and request.seq <= current["hello_seq"]
            ):
                raise ValueError("Stale hello sequence")
            if assigned is not None and assigned["role"] == "mystery":
                self.db.execute(
                    "UPDATE placement_fact SET removed_ms=? WHERE node_id=? AND removed_ms IS NULL",
                    (now.wall_ms, request.producer),
                )
            self.db.execute("DELETE FROM node_state WHERE node_id=?", (request.producer,))
            self.db.execute(
                """
                INSERT INTO node_state
                (node_id,boot,connection,hub_boot,release,protocol,anchor_node_ms,anchor_hub_ms,
                 sync_node_ms,sync_hub_ms,hello_seq,fault)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    request.producer,
                    request.boot,
                    connection,
                    self.hub_boot,
                    release,
                    version,
                    node_time,
                    now.mono_ms,
                    node_time,
                    now.mono_ms,
                    request.seq,
                    current["fault"]
                    if current is not None and current["boot"] == request.boot else None,
                ),
            )
        return scope

    def bound(self, request: Envelope) -> sqlite3.Row:
        if request.scope is None:
            raise ValueError("Message needs a live scope")
        scope = Scope.parse(request.scope)
        current = installation(self.db)
        row: sqlite3.Row | None = self.db.execute(
            """
            SELECT s.*,o.object_id,n.role,n.expected_release
            FROM node_state s JOIN node n ON n.id=s.node_id AND n.revoked=0
            LEFT JOIN object_node o ON o.node_id=s.node_id
            WHERE s.node_id=? AND s.boot=? AND s.connection=? AND s.hub_boot=? AND s.protocol=?
            """,
            (request.producer, request.boot, scope.connection, self.hub_boot, request.v),
        ).fetchone()
        if row is None or (scope.hub_boot, scope.recovery) != (
            self.hub_boot,
            current["recovery_id"],
        ):
            raise ValueError("Stale node scope")
        return row

    def snapshot(self, node: str, admitting: bool) -> dict[str, object]:
        current = installation(self.db)
        object_row = self.db.execute(
            """
            SELECT o.id,o.role FROM object_node a JOIN object o ON o.id=a.object_id
            WHERE a.node_id=? AND o.story_id=? AND o.removed_ms IS NULL
            """,
            (node, current["story_id"]),
        ).fetchone()
        body: dict[str, object] = {
            "exhibit": "open" if admitting else "closed",
            "story": current["story_id"],
            "gate_rev": current["gate_rev"],
            "settings_epoch": current["settings_epoch"],
            "content_epoch": current["content_epoch"],
            "eligibility_epoch": current["eligibility_epoch"],
            "object": None,
            "settings": None,
            "manifest": [],
            "eligible_visits": [],
        }
        if object_row is None:
            return body
        object_id = str(object_row["id"])
        body["object"] = object_id
        mystery = object_row["role"] == "mystery"
        body["settings"] = asdict(object_settings(self.db, object_id, mystery))
        body["manifest"] = [
            dict(row)
            for row in self.db.execute(
                """
            SELECT c.id,c.object_id,c.language_id,c.purpose,c.audio_digest,c.murmur_digest
            FROM content_revision c JOIN language l ON l.id=c.language_id AND l.published=1
            JOIN object o ON o.id=c.object_id AND o.removed_ms IS NULL
            WHERE c.story_id=? AND (c.current=1 OR EXISTS (
                SELECT 1 FROM placement_fact f WHERE f.selected_revision_id=c.id
                AND f.removed_ms IS NULL AND f.node_id=?
            )) AND
                ((c.object_id=? AND c.purpose!='prompt') OR (? AND c.purpose='prompt'))
            ORDER BY c.id
            """,
                (current["story_id"], node, object_id, mystery),
            )
        ]
        if admitting:
            identity = "p.nfc_id AS tag" if mystery else "p.beacon_id AS beacon"
            body["eligible_visits"] = [
                dict(row)
                for row in self.db.execute(
                    f"""
                SELECT {identity},a.journey_id AS journey,a.generation,a.language_id AS language,
                       a.eligibility_epoch
                FROM active_visit a JOIN token_pairing p ON p.token_id=a.token_id
                JOIN language l ON l.id=a.language_id AND l.published=1
                ORDER BY a.journey_id
                """
                )
            ]
        return body

    def update(self, request: Envelope, now: Moment, health: bool = False) -> None:
        sequence = "health_seq" if health else "status_seq"
        with mutation(self.db):
            state = self.bound(request)
            if request.seq <= state[sequence]:
                raise ValueError("Stale node status")
            values = tuple(
                integer(request.body.get(key))
                for key in (
                    "settings_epoch",
                    "content_epoch",
                    "gate_rev",
                    "eligibility_epoch",
                )
            )
            self.db.execute(
                "UPDATE node_state SET settings_epoch=?,content_epoch=?,gate_rev=?,"
                f" eligibility_epoch=?,seen_mono_ms=?,seen_ms=?,{sequence}=? WHERE node_id=?",
                (*values, now.mono_ms, now.wall_ms, request.seq, request.producer),
            )
            if health:
                self.record_health(request, state, now)

    def record_health(self, request: Envelope, state: sqlite3.Row, now: Moment) -> None:
        temp = request.body.get("temp_mc")
        temperature = None if temp is None else integer(temp, minimum=-40_000, maximum=200_000)
        fault = named(request.body.get("fault"), maximum=24)
        if fault not in FAULTS:
            raise ValueError("Unknown node fault")
        node_ms = integer(request.body.get("clock_ms"), minimum=state["anchor_node_ms"])
        self.db.execute(
            "UPDATE node_state SET uptime_s=?,temp_mc=?,disk_free_bytes=?,"
            " memory_used_bytes=?,fault=?,sync_node_ms=?,sync_hub_ms=? WHERE node_id=?",
            (
                integer(request.body.get("uptime_s")),
                temperature,
                integer(request.body.get("disk_free_bytes")),
                integer(request.body.get("memory_used_bytes")),
                fault,
                node_ms,
                now.mono_ms,
                request.producer,
            ),
        )

    def ready(self, node: str, now_ms: int, *, require_settings: bool = True) -> bool:
        row = self.db.execute(
            """
            SELECT 1 FROM node_state s JOIN node n ON n.id=s.node_id AND n.revoked=0
            JOIN installation i ON i.id=1
            WHERE s.node_id=? AND s.hub_boot=? AND s.seen_mono_ms>? AND s.seen_mono_ms<=?
            AND (?=0 OR s.settings_epoch=i.settings_epoch) AND coalesce(s.fault,'none')='none'
            """,
            (node, self.hub_boot, now_ms - READY_MS, now_ms, require_settings),
        ).fetchone()
        return row is not None

    def lease(self, request: Envelope, now: Moment, admitting: bool) -> dict[str, object] | None:
        state = self.bound(request)
        current = installation(self.db)
        check = request.body.get("check_id")
        if check is None and not admitting:
            return self._refuse(request, "exhibit_closed")
        if check is not None:
            check_id = identifier(check)
            permitted = self.db.execute(
                """
                SELECT 1 FROM object_check WHERE id=? AND node_id=? AND hub_boot=?
                AND scope=? AND purpose='audible'
                AND ((state='playing' AND deadline_ms+?>?)
                     OR (state='pending' AND deadline_ms>?))
                """,
                (
                    check_id, request.producer, self.hub_boot, state["connection"],
                    LEASE_MS, now.mono_ms, now.mono_ms,
                ),
            ).fetchone()
            if permitted is None:
                return self._refuse(request, "check_not_running")
        fields = ("settings_epoch", "content_epoch", "gate_rev", "eligibility_epoch")
        if state["object_id"] is None:
            return self._refuse(request, "no_object")
        if (state["fault"] or "none") != "none":
            return self._refuse(request, "node_fault")
        for field in fields:
            if state[field] != current[field]:
                return self._refuse(request, NOT_APPLIED[field])
        if not self.ready(request.producer, now.mono_ms):
            return self._refuse(request, "health_overdue")
        if any(request.body.get(key) != current[key] for key in ("gate_rev", "eligibility_epoch")):
            return self._refuse(request, "request_out_of_date")
        sent = integer(request.body.get("sent_ms"))
        projected = state["sync_hub_ms"] + sent - state["sync_node_ms"]
        if sent < state["anchor_node_ms"] or not -EARLY_MS <= now.mono_ms - projected < LEASE_MS:
            return self._refuse(request, "request_late")
        started = min(projected, now.mono_ms)
        expiry = started + 5000
        result = {key: request.body[key] for key in ("gate_rev", "eligibility_epoch")}
        result.update(nonce=identifier(request.body.get("nonce")), valid_ms=5000)
        with mutation(self.db):
            if check is not None:
                result["check_id"] = check
                self.db.execute(
                    "UPDATE object_check SET deadline_ms=max(deadline_ms,?)"
                    " WHERE id=? AND state='playing'",
                    (started, check),
                )
            else:
                prior_start, prior_end = state["permit_from_ms"], state["permit_until_ms"]
                if state["permit_gate"] == current["gate_rev"] and prior_end is not None:
                    if started <= prior_end:
                        started, expiry = min(started, prior_start), max(expiry, prior_end)
                self.db.execute(
                    "UPDATE node_state SET permit_from_ms=?,permit_until_ms=?,permit_gate=?"
                    " WHERE node_id=?",
                    (started, expiry, current["gate_rev"], request.producer),
                )
            self.db.execute(
                "UPDATE node_state SET sync_node_ms=?,sync_hub_ms=? WHERE node_id=?",
                (sent, now.mono_ms, request.producer),
            )
        self.refusals.pop(request.producer, None)
        return result

    def _refuse(self, request: Envelope, reason: str) -> dict[str, object] | None:
        self.refusals[request.producer] = reason
        return None
