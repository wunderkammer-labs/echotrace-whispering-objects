import json
import sqlite3
from datetime import datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from hub.db.store import mutation
from hub.services.clock_state import reference_ms
from hub.services.registry import Registry
from hub.services.time import Moment
from hub.services.visits import installation


def signal_issue(
    db: sqlite3.Connection,
    key: str,
    subject: str,
    kind: str,
    level: str,
    active: bool,
    now: Moment,
    object_id: str | None = None,
) -> None:
    prior = db.execute("SELECT fact_id FROM active_issue WHERE key=?", (key,)).fetchone()
    if active and prior is None:
        fact = str(uuid4())
        db.execute(
            "INSERT INTO issue_fact VALUES (?,?,?,?,?,?,?,NULL)",
            (fact, installation(db)["story_id"], object_id, subject, kind, level, now.wall_ms),
        )
        db.execute("INSERT INTO active_issue VALUES (?,?)", (key, fact))
    if not active and prior is not None:
        db.execute("UPDATE issue_fact SET resolved_ms=? WHERE id=?", (now.wall_ms, prior[0]))
        db.execute("DELETE FROM active_issue WHERE key=?", (key,))


GRACE_MS = 120_000
CERTIFICATE_WARNING_MS = 30 * 86_400_000
RECEIPT_GRACE_MS = 120_000
RETENTION_DAYS = (("device_log", 90), ("activity_log", 365))


def held(since: dict[str, int], key: str, condition: bool, now: Moment) -> bool:
    if not condition:
        since.pop(key, None)
        return False
    first = since.setdefault(key, now.mono_ms)
    return now.mono_ms - first >= GRACE_MS


class Diagnostics:
    def __init__(self, db: sqlite3.Connection, registry: Registry, started_mono_ms: int) -> None:
        self.db = db
        self.registry = registry
        self.started_mono_ms = started_mono_ms
        self.since: dict[str, int] = {}
        self.certificate_expiry_ms: int | None = None

    def held(self, key: str, condition: bool, now: Moment) -> bool:
        return held(self.since, key, condition, now)

    def observe(self, now: Moment) -> None:
        settled = now.mono_ms - self.started_mono_ms >= GRACE_MS
        with mutation(self.db):
            state = installation(self.db)
            signal_issue(
                self.db,
                "clock",
                "hub",
                "clock_unconfirmed",
                "check_today",
                settled and not bool(state["clock_confirmed"]),
                now,
            )
            reference = reference_ms(self.db, now)
            expiry = self.certificate_expiry_ms
            signal_issue(
                self.db,
                "certificates",
                "hub",
                "certificate_expiring",
                "check_today",
                bool(reference)
                and expiry is not None
                and expiry - reference <= CERTIFICATE_WARNING_MS,
                now,
            )
            rows = self.db.execute(
                """
                SELECT o.id AS object_id,a.node_id,s.settings_epoch,s.release,n.expected_release
                FROM object o LEFT JOIN object_node a ON a.object_id=o.id
                LEFT JOIN node n ON n.id=a.node_id
                LEFT JOIN node_state s ON s.node_id=a.node_id AND s.hub_boot=?
                WHERE o.story_id=? AND o.removed_ms IS NULL
                """,
                (self.registry.hub_boot, state["story_id"]),
            ).fetchall()
            for row in rows:
                obj, node = row["object_id"], row["node_id"]
                behind = row["settings_epoch"] not in (None, state["settings_epoch"])
                stale = self.held(f"settings/{obj}", behind, now)
                signal_issue(
                    self.db,
                    f"settings/{obj}",
                    "object",
                    "old_settings",
                    "check_today",
                    stale,
                    now,
                    obj,
                )
                unassigned = node is None
                silent = (
                    not unassigned and not self.registry.ready(node, now.mono_ms) and not behind
                )
                signal_issue(
                    self.db,
                    f"silent/{obj}",
                    "object",
                    "not_responding",
                    "fix_now",
                    settled and (silent or (unassigned and bool(state["is_open"]))),
                    now,
                    obj,
                )
                outdated = row["release"] not in (None, row["expected_release"])
                signal_issue(
                    self.db,
                    f"release/{obj}",
                    "object",
                    "old_release",
                    "check_today",
                    self.held(f"release/{obj}", outdated, now),
                    now,
                    obj,
                )

    def prune_receipts(self, now: Moment) -> None:
        earlier_boots_done = now.mono_ms - self.started_mono_ms >= RECEIPT_GRACE_MS
        with mutation(self.db):
            for table in ("staff_operation", "ingest_receipt"):
                self.db.execute(
                    f"DELETE FROM {table} WHERE (boot=? AND expires_mono_ms<?) OR (boot!=? AND ?)",
                    (now.boot, now.mono_ms, now.boot, earlier_boots_done),
                )

    def rotate_logs(self, now: Moment) -> None:
        reference = reference_ms(self.db, now)
        if not reference:
            return
        local = datetime.fromtimestamp(
            reference / 1000, ZoneInfo(installation(self.db)["timezone"])
        )
        midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
        with mutation(self.db):
            for table, days in RETENTION_DAYS:
                oldest = int((midnight - timedelta(days=days)).timestamp() * 1000)
                self.db.execute(f"DELETE FROM {table} WHERE occurred_ms<?", (oldest,))


def log_health(db: sqlite3.Connection, node: str, message: dict[str, object], now: Moment) -> None:
    safe = {
        key: message.get(key)
        for key in (
            "uptime_s",
            "temp_mc",
            "disk_free_bytes",
            "memory_used_bytes",
            "fault",
        )
    }
    with mutation(db):
        db.execute(
            "INSERT INTO device_log(node_id,occurred_ms,kind,details) VALUES (?,?,'health',?)",
            (node, now.wall_ms, json.dumps(safe, allow_nan=False)),
        )
