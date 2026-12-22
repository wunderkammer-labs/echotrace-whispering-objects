import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

from hub.db.store import mutation
from hub.services.clock_state import reference_ms
from hub.services.device_log import can_write
from hub.services.device_log import write as log_device
from hub.services.exhibit import available_asset, incomplete_objects, published_files
from hub.services.registry import READY_MS, Registry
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
        if key != "device_log_limit":
            node = subject if db.execute(
                "SELECT 1 FROM node WHERE id=?", (subject,)
            ).fetchone() else None
            log_device(
                db, subject, "Error" if level == "fix_now" else "Warning",
                "issue_raised", f"{kind} ({_issue_subject(db, key, object_id)})", now,
                node_id=node,
            )
    if not active and prior is not None:
        recorded = db.execute(
            "SELECT object_id FROM issue_fact WHERE id=?", (prior[0],),
        ).fetchone()
        db.execute("UPDATE issue_fact SET resolved_ms=? WHERE id=?", (now.wall_ms, prior[0]))
        db.execute("DELETE FROM active_issue WHERE key=?", (key,))
        if key != "device_log_limit":
            node = subject if db.execute(
                "SELECT 1 FROM node WHERE id=?", (subject,)
            ).fetchone() else None
            log_device(
                db, subject, "Information", "issue_resolved",
                f"{kind} ({_issue_subject(db, key, recorded[0] if recorded else None)})", now,
                node_id=node,
            )


def _issue_subject(db: sqlite3.Connection, key: str, object_id: str | None) -> str:
    _, _, suffix = key.partition("/")
    named = db.execute(
        "SELECT name FROM object WHERE id=?", (object_id or suffix,),
    ).fetchone()
    if named is not None:
        return str(named[0])
    token = db.execute("SELECT number FROM token WHERE id=?", (suffix,)).fetchone()
    if token is not None:
        return f"Token {token[0]}"
    return key


def resolve_object_issues(db: sqlite3.Connection, object_id: str, now: Moment) -> None:
    for key, subject, kind, level in db.execute(
        "SELECT a.key,f.subject,f.kind,f.level FROM active_issue a"
        " JOIN issue_fact f ON f.id=a.fact_id WHERE f.object_id=?",
        (object_id,),
    ).fetchall():
        signal_issue(db, key, subject, kind, level, False, now, object_id)


GRACE_MS = 120_000
CERTIFICATE_WARNING_MS = 30 * 86_400_000
RECEIPT_GRACE_MS = 120_000
DEVICE_LOG_LIMIT_BYTES = 500_000_000
DEVICE_LOG_DAYS = 90
ACTIVITY_LOG_DAYS = 365


def held(since: dict[str, int], key: str, condition: bool, now: Moment) -> bool:
    if not condition:
        since.pop(key, None)
        return False
    first = since.setdefault(key, now.mono_ms)
    return now.mono_ms - first >= GRACE_MS


class Diagnostics:
    def __init__(
        self, db: sqlite3.Connection, registry: Registry, started_mono_ms: int,
        assets: Path | None = None,
    ) -> None:
        self.db = db
        self.registry = registry
        self.started_mono_ms = started_mono_ms
        self.since: dict[str, int] = {}
        self.certificate_expiry_ms: int | None = None
        self.assets = assets
        self.media_scope: tuple[str | None, int] | None = None
        self.media_next_ms = 0
        self.media_missing: set[str] = set()
        self.node_online: dict[str, bool] = {}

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
                SELECT o.id AS object_id,o.name AS name,o.role AS role,a.node_id,
                       s.settings_epoch,s.release,
                       n.expected_release,s.seen_mono_ms
                FROM object o LEFT JOIN object_node a ON a.object_id=o.id
                LEFT JOIN node n ON n.id=a.node_id
                LEFT JOIN node_state s ON s.node_id=a.node_id AND s.hub_boot=?
                WHERE o.story_id=? AND o.removed_ms IS NULL
                """,
                (self.registry.hub_boot, state["story_id"]),
            ).fetchall()
            incomplete = incomplete_objects(self.db, state["story_id"]) | self.missing_media(
                state, now.mono_ms,
            )
            for row in rows:
                obj, node = row["object_id"], row["node_id"]
                if node is not None:
                    seen = row["seen_mono_ms"]
                    online = seen is not None and now.mono_ms - READY_MS < seen <= now.mono_ms
                    previous = self.node_online.get(node)
                    self.node_online[node] = online
                    if previous is True and not online:
                        log_device(
                            self.db, node, "Warning", "node_contact_lost",
                            f"{row['name']} stopped reporting", now, node_id=node,
                        )
                    elif previous is False and online:
                        log_device(
                            self.db, node, "Information", "node_contact_restored",
                            f"{row['name']} is reporting again", now, node_id=node,
                        )
                unassigned = node is None
                silent = not unassigned and (
                    not self.registry.ready(node, now.mono_ms, require_settings=False)
                    or self.unanswered_readiness(obj, node)
                )
                shown_silent = silent and (settled or self.active(f"silent/{obj}"))
                signal_issue(
                    self.db,
                    f"silent/{obj}",
                    "object",
                    "not_responding",
                    "fix_now",
                    shown_silent,
                    now,
                    obj,
                )
                behind = row["settings_epoch"] not in (None, state["settings_epoch"])
                stale = self.held(f"settings/{obj}", behind, now) or (
                    behind and self.active(f"settings/{obj}")
                )
                signal_issue(
                    self.db,
                    f"settings/{obj}",
                    "object",
                    "old_settings",
                    "check_today",
                    stale and not shown_silent,
                    now,
                    obj,
                )
                signal_issue(
                    self.db,
                    f"unassigned/{obj}",
                    "object",
                    "unassigned",
                    "fix_now",
                    unassigned and bool(state["is_open"]),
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
                signal_issue(
                    self.db, f"content/{obj}", "object", "missing_content", "fix_now",
                    obj in incomplete, now, obj,
                )

    def active(self, key: str) -> bool:
        return bool(self.db.execute("SELECT 1 FROM active_issue WHERE key=?", (key,)).fetchone())

    def unanswered_readiness(self, obj: str, node: str) -> bool:
        row = self.db.execute(
            "SELECT c.state,c.deadline_ms,n.seen_mono_ms FROM object_check c"
            " JOIN node_state n ON n.node_id=c.node_id AND n.connection=c.scope"
            " WHERE c.object_id=? AND c.node_id=? AND c.hub_boot=? AND c.purpose='readiness'"
            " ORDER BY c.deadline_ms DESC,c.rowid DESC LIMIT 1",
            (obj, node, self.registry.hub_boot),
        ).fetchone()
        return bool(
            row and row["state"] in ("failed", "expired")
            and (row["seen_mono_ms"] is None or row["seen_mono_ms"] <= row["deadline_ms"])
        )

    def missing_media(self, state: sqlite3.Row, now_ms: int) -> set[str]:
        assets = self.assets
        if assets is None:
            return set()
        scope = (state["story_id"], state["content_epoch"])
        if self.media_scope != scope or now_ms >= self.media_next_ms:
            self.media_scope = scope
            self.media_next_ms = now_ms + 5000
            self.media_missing = {
                row["object_id"] for row in published_files(self.db, state["story_id"])
                if not available_asset(assets, row["audio_digest"])
                or not available_asset(assets, row["transcript_digest"])
            }
        return self.media_missing

    def prune_receipts(self, now: Moment) -> None:
        earlier_boots_done = now.mono_ms - self.started_mono_ms >= RECEIPT_GRACE_MS
        with mutation(self.db):
            for table in ("staff_operation", "ingest_receipt"):
                self.db.execute(
                    f"DELETE FROM {table} WHERE (boot=? AND expires_mono_ms<?) OR (boot!=? AND ?)",
                    (now.boot, now.mono_ms, now.boot, earlier_boots_done),
                )

    def backup_reminder(self, now: Moment, reference: int) -> None:
        last = self.db.execute(
            "SELECT max(occurred_ms) FROM activity_log WHERE kind='backup_downloaded'"
        ).fetchone()[0]
        anchor = last or self.db.execute(
            "SELECT min(occurred_ms) FROM activity_log"
        ).fetchone()[0]
        signal_issue(
            self.db, "backup_due", "hub", "backup_due", "reminder",
            anchor is not None and reference - anchor >= 30 * 86_400_000, now,
        )

    def rotate_logs(self, now: Moment) -> None:
        reference = reference_ms(self.db, now)
        if reference:
            rotate_logs(self.db, now, reference)
            with mutation(self.db):
                self.backup_reminder(now, reference)


def rotate_logs(
    db: sqlite3.Connection, now: Moment, reference: int, limit_bytes: int = DEVICE_LOG_LIMIT_BYTES,
) -> None:
    local = datetime.fromtimestamp(
        reference / 1000, ZoneInfo(installation(db)["timezone"])
    )
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)

    def boundary(days_ago: int) -> int:
        return int((midnight - timedelta(days=days_ago)).timestamp() * 1000)

    def size(first: int, last: int | None = None) -> int:
        row = db.execute(
            "SELECT coalesce(sum(24+length(cast(kind AS blob))+length(cast(details AS blob))"
            "+coalesce(length(cast(node_id AS blob)),0)),0)"
            " FROM device_log WHERE occurred_ms>=?" +
            (" AND occurred_ms<?" if last is not None else ""),
            (first, last) if last is not None else (first,),
        ).fetchone()
        return int(row[0])

    with mutation(db):
        oldest = boundary(DEVICE_LOG_DAYS - 1)
        today = boundary(0)
        db.execute("DELETE FROM activity_log WHERE occurred_ms<?", (boundary(ACTIVITY_LOG_DAYS),))
        db.execute("DELETE FROM device_log WHERE occurred_ms<?", (oldest,))
        total = size(oldest)
        current = size(today)
        if total >= limit_bytes:
            for days_ago in range(DEVICE_LOG_DAYS - 1, 0, -1):
                first, last = boundary(days_ago), boundary(days_ago - 1)
                total -= size(first, last)
                db.execute("DELETE FROM device_log WHERE occurred_ms>=? AND occurred_ms<?",
                           (first, last))
                if total < limit_bytes:
                    break
        signal_issue(
            db, "device_log_limit", "hub", "device_log_limit", "check_today",
            current >= limit_bytes, now,
        )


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
    if not can_write(db):
        return
    with mutation(db):
        db.execute(
            "INSERT INTO device_log(node_id,occurred_ms,kind,details) VALUES (?,?,'health',?)",
            (node, now.wall_ms, json.dumps(safe, allow_nan=False)),
        )
