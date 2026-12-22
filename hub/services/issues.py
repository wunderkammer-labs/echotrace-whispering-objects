import os
import shutil
import sqlite3
from dataclasses import dataclass

from hub.db.store import mutation
from hub.services.diagnostics import GRACE_MS, held, signal_issue
from hub.services.node_faults import object_fault
from hub.services.registry import READY_MS, Registry
from hub.services.time import Moment
from hub.services.visits import installation

TOKEN_UNSEEN_MS = 2 * 3_600_000
STORAGE_FULL_PERCENT = 85

DISPLAY = {
    "hub_unreachable": "the hub cannot reach the objects",
    "not_responding": "{name} is silent",
    "unassigned": "{name} has no node",
    "missing_content": "{name} is missing a file",
    "battery_low": "Token {number} battery {level}",
    "token_unseen": "Token {number} has not been seen for hours",
    "old_settings": "{name} is on older settings",
    "old_release": "{name} is on older software",
    "storage_full": "hub storage is nearly full",
    "clock_unconfirmed": "the hub clock needs checking",
    "certificate_expiring": "a hub certificate expires soon",
    "recovery_stick_missing": "the hub needs a recovery stick",
    "recovery_stick_stale": "the recovery stick needs updating",
    "backup_due": "a backup is due",
    "software_update_available": "a software update is available",
    "device_log_limit": "today’s device log has reached its limit",
}

LEVEL_ORDER = "CASE level WHEN 'fix_now' THEN 0 WHEN 'check_today' THEN 1 ELSE 2 END"


@dataclass(frozen=True)
class Issue:
    key: str
    kind: str
    level: str
    raised_ms: int
    subject: str
    object_id: str | None
    object_name: str | None
    token_number: str | None
    battery: str | None


@dataclass(frozen=True)
class Badge:
    open: bool
    level: str
    text: str
    count: int


def open_issues(db: sqlite3.Connection, *, limit: int = -1, offset: int = 0) -> list[Issue]:
    rows = db.execute(
        f"""
        SELECT a.key AS key,f.kind,f.level,f.raised_ms,f.subject,f.object_id,
               o.name AS object_name,t.number AS token_number,t.battery
        FROM active_issue a
        JOIN issue_fact f ON f.id=a.fact_id
        LEFT JOIN object o ON o.id=f.object_id
        LEFT JOIN token t ON t.id=CASE WHEN f.subject='token'
             THEN substr(a.key,instr(a.key,'/')+1) END
        ORDER BY {LEVEL_ORDER},f.raised_ms,a.key
        LIMIT ? OFFSET ?
        """, (limit, offset),
    ).fetchall()
    return [
        Issue(
            key=row["key"],
            kind=row["kind"],
            level=row["level"],
            raised_ms=row["raised_ms"],
            subject=row["subject"],
            object_id=row["object_id"],
            object_name=row["object_name"],
            token_number=row["token_number"],
            battery=row["battery"],
        )
        for row in rows
    ]


def issue_totals(db: sqlite3.Connection) -> dict[str, int]:
    return dict(db.execute(
        "SELECT f.level,count(*) FROM active_issue a JOIN issue_fact f ON f.id=a.fact_id"
        " GROUP BY f.level"
    ).fetchall())


def issue_text(issue: Issue, db: sqlite3.Connection | None = None) -> str:
    fault = (
        object_fault(db, issue.object_id)
        if db is not None and issue.kind == "not_responding" and issue.object_id else None
    )
    if fault is not None:
        return f"{issue.object_name or 'an object'} {fault.problem}"
    template = DISPLAY[issue.kind]
    if issue.kind == "battery_low":
        level = "very low" if issue.battery == "very_low" else "low"
        return template.format(number=issue.token_number, level=level)
    return template.format(name=issue.object_name or "an object", number=issue.token_number)


def _count(n: int) -> str:
    return f"{n} issue" if n == 1 else f"{n} issues"


def badge(db: sqlite3.Connection, now: Moment, *, tablet: bool = False) -> Badge:
    return badge_for(db, bool(installation(db)["is_open"]), issue_totals(db), tablet=tablet)


def badge_for(
    db: sqlite3.Connection, opened: bool, totals: dict[str, int], *, tablet: bool = False,
) -> Badge:
    level = "fix_now" if totals.get("fix_now") else "check_today"
    counted = totals.get(level, 0)
    if not counted:
        return Badge(opened, "ready", "System ready", 0)
    label = "Fix now" if level == "fix_now" else "Check today"
    named = open_issues(db, limit=1) if counted == 1 and not tablet else []
    if named and named[0].kind == "unassigned":
        named = []
    detail = issue_text(named[0], db) if named else _count(counted)
    return Badge(opened, level, f"{label}: {detail}", counted)


class Issues:
    def __init__(self, db: sqlite3.Connection, registry: Registry, started_mono_ms: int) -> None:
        self.db = db
        self.registry = registry
        self.started_mono_ms = started_mono_ms
        self.since: dict[str, int] = {}
        path = db.execute("PRAGMA database_list").fetchone()[2]
        self.storage_path = os.path.dirname(path) or "."

    def observe(self, now: Moment) -> None:
        settled = now.mono_ms - self.started_mono_ms >= GRACE_MS
        with mutation(self.db):
            state = installation(self.db)
            story = state["story_id"]
            assigned = self.db.execute(
                "SELECT count(*) FROM object o JOIN object_node a ON a.object_id=o.id"
                " WHERE o.story_id=? AND o.removed_ms IS NULL",
                (story,),
            ).fetchone()[0]
            reached = self.db.execute(
                "SELECT count(DISTINCT a.object_id) FROM object o"
                " JOIN object_node a ON a.object_id=o.id"
                " JOIN node_state s ON s.node_id=a.node_id AND s.hub_boot=?"
                " WHERE o.story_id=? AND o.removed_ms IS NULL"
                " AND s.seen_mono_ms>? AND s.seen_mono_ms<=?",
                (self.registry.hub_boot, story, now.mono_ms - READY_MS, now.mono_ms),
            ).fetchone()[0]
            signal_issue(
                self.db,
                "hub/reach",
                "hub",
                "hub_unreachable",
                "fix_now",
                settled and assigned > 0 and reached == 0,
                now,
            )
            usage = shutil.disk_usage(self.storage_path)
            percent = usage.used / (usage.used + usage.free) * 100
            signal_issue(
                self.db,
                "hub/storage",
                "hub",
                "storage_full",
                "check_today",
                held(self.since, "storage", percent > STORAGE_FULL_PERCENT, now),
                now,
            )
            tokens = self.db.execute(
                "SELECT id,state,battery FROM token WHERE battery IS NOT NULL"
            ).fetchall()
            for row in tokens:
                signal_issue(
                    self.db,
                    f"battery/{row['id']}",
                    "token",
                    "battery_low",
                    "check_today",
                    row["state"] in ("desk", "out") and row["battery"] in ("low", "very_low"),
                    now,
                )
            seen = self.db.execute(
                """
                SELECT t.id,t.state,t.last_seen_ms,j.checkout_ms
                FROM token t
                LEFT JOIN active_visit v ON v.token_id=t.id
                LEFT JOIN journey j ON j.id=v.journey_id
                """
            ).fetchall()
            for row in seen:
                last = row["last_seen_ms"]
                if last is None:
                    last = row["checkout_ms"]
                signal_issue(
                    self.db,
                    f"unseen/{row['id']}",
                    "token",
                    "token_unseen",
                    "check_today",
                    row["state"] == "out"
                    and last is not None
                    and last <= now.wall_ms - TOKEN_UNSEEN_MS,
                    now,
                )
