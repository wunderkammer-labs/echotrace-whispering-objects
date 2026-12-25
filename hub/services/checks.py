import sqlite3
from uuid import uuid4

from hub.db.store import mutation
from hub.services.registry import Registry
from shared.incidents import record
from shared.mqtt_topics import Envelope, identifier

PERMISSION_MS = 5_000


class Checks:
    def __init__(self, db: sqlite3.Connection, registry: Registry) -> None:
        self.db = db
        self.registry = registry
        self.hub_boot = registry.hub_boot

    def new_check(
        self, object_id: str, purpose: str, now_ms: int, batch_id: str,
        *, deadline_ms: int | None = None,
    ) -> str:
        with mutation(self.db):
            row = self.db.execute(
                "SELECT s.* FROM object_node a JOIN node_state s ON s.node_id=a.node_id"
                " WHERE a.object_id=? AND s.hub_boot=?",
                (object_id, self.hub_boot),
            ).fetchone()
            if row is None:
                raise ValueError("Object has no responding node")
            self.db.execute(
                "UPDATE object_check SET state='expired' WHERE object_id=? AND purpose=?"
                " AND state IN ('pending','playing')"
                " AND NOT EXISTS (SELECT 1 FROM routine_object r WHERE r.check_id=object_check.id)"
                " AND ? IS NULL",
                (object_id, purpose, deadline_ms),
            )
            check = str(uuid4())
            self.db.execute(
                "INSERT INTO object_check VALUES (?,?,?,?,?,?,?,?,'pending')",
                (
                    check,
                    row["node_id"],
                    object_id,
                    self.hub_boot,
                    row["connection"],
                    batch_id,
                    purpose,
                    now_ms + 10_000 if deadline_ms is None else deadline_ms,
                ),
            )
            return check

    def check_result(self, message: Envelope, now_ms: int) -> bool:
        with mutation(self.db):
            state = self.registry.bound(message)
            check = identifier(message.body.get("check_id"))
            row = self.db.execute(
                "SELECT * FROM object_check WHERE id=? AND node_id=? AND scope=? AND hub_boot=?",
                (check, message.producer, state["connection"], self.hub_boot),
            ).fetchone()
            if row is None or state["object_id"] != row["object_id"]:
                return False
            outcome = message.body.get("result")
            if row["state"] == "pending" and now_ms < row["deadline_ms"]:
                allowed = (
                    ("ready", "failed") if row["purpose"] == "readiness" else ("playing", "failed")
                )
            elif row["state"] == "playing" and now_ms < row["deadline_ms"] + PERMISSION_MS:
                allowed = ("played", "failed")
            else:
                return False
            if outcome not in allowed:
                return False
            self.db.execute("UPDATE object_check SET state=? WHERE id=?", (outcome, check))
            return True

    def expire_checks(self, now_ms: int) -> None:
        with mutation(self.db):
            unanswered = self.db.execute(
                "SELECT id,node_id,object_id,purpose,state FROM object_check"
                " WHERE (state='pending' AND (deadline_ms<=? OR hub_boot!=?))"
                " OR (state='playing' AND (hub_boot!=? OR deadline_ms + ? <= ?))",
                (now_ms, self.hub_boot, self.hub_boot, PERMISSION_MS, now_ms),
            ).fetchall()
            self.db.execute(
                "UPDATE object_check SET state='expired' WHERE state='pending'"
                " AND (deadline_ms<=? OR hub_boot!=?)",
                (now_ms, self.hub_boot),
            )
            self.db.execute(
                "UPDATE object_check SET state='failed' WHERE state='playing'"
                " AND (hub_boot!=? OR deadline_ms + ? <= ?)",
                (self.hub_boot, PERMISSION_MS, now_ms),
            )
        for row in unanswered:
            record(
                "check", "check_unanswered", "failed",
                reason="no_answer" if row["state"] == "pending" else "never_finished",
                attempt=row["id"], node=row["node_id"], object=row["object_id"],
                purpose=row["purpose"],
            )
