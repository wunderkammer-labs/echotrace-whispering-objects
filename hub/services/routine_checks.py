import sqlite3
import time
from collections.abc import Callable
from uuid import uuid4

from hub.db.store import mutation
from hub.services.time import Moment
from hub.services.visits import installation
from shared.incidents import record

CHECK_MS = 10_000
HUB_TICK_MS = 1000
HUB_GRACE_MS = 3000
STAFF_CLOCK_BOOT = str(uuid4())


class InterruptedCheck(ValueError):
    pass


def hub_moment(db: sqlite3.Connection) -> Moment:
    mono_ms = time.monotonic_ns() // 1_000_000
    runtime = db.execute("SELECT * FROM routine_runtime WHERE id=1").fetchone()
    if runtime is None or runtime["clock_recovery"] or not (
        0 <= mono_ms - runtime["tick_ms"] <= HUB_GRACE_MS
    ):
        raise InterruptedCheck("The hub needs to finish a fresh check.")
    confirmed = bool(installation(db)["clock_confirmed"])
    return Moment(int(time.time() * 1000), mono_ms, runtime["boot"], confirmed)


def staff_moment(db: sqlite3.Connection) -> Moment:
    try:
        return hub_moment(db)
    except InterruptedCheck:
        return Moment(
            int(time.time() * 1000), time.monotonic_ns() // 1_000_000, STAFF_CLOCK_BOOT, False,
        )


def live_session(db: sqlite3.Connection) -> str | None:
    row = db.execute("SELECT id FROM exhibit_session WHERE close_reason IS NULL").fetchone()
    return None if row is None else str(row["id"])


def exhibit_objects(db: sqlite3.Connection, story: str | None) -> list[sqlite3.Row]:
    return db.execute(
        "SELECT o.id,o.name,o.location,o.role,a.node_id FROM object o"
        " LEFT JOIN object_node a ON a.object_id=o.id"
        " WHERE o.story_id=? AND o.removed_ms IS NULL ORDER BY o.position,o.id", (story,),
    ).fetchall()


def start(
    db: sqlite3.Connection, kind: str, account: str, staff_session: str,
    sample: Callable[[sqlite3.Connection], Moment] = hub_moment,
    *, request_id: str | None = None,
) -> str:
    with mutation(db):
        now = sample(db)
        state = installation(db)
        exhibit_session = live_session(db)
        if kind == "close" and (not state["is_open"] or exhibit_session is None):
            raise ValueError("The exhibit is already closed.")
        if request_id is not None:
            prior = db.execute("SELECT * FROM routine_batch WHERE id=?", (request_id,)).fetchone()
            if prior is not None:
                owned_batch(db, kind, request_id, account, staff_session, now)
                return request_id
        expire_staff_batch(db, staff_session, kind)
        key = request_id or str(uuid4())
        db.execute(
            "INSERT INTO routine_batch VALUES (?,?,?,?,?,?,?,?,?,?,?,?,NULL)", (
                key, kind, account, staff_session, state["story_id"], state["gate_rev"],
                state["settings_epoch"], state["content_epoch"], exhibit_session,
                now.boot, now.mono_ms, now.mono_ms + CHECK_MS,
            ),
        )
        db.executemany(
            "INSERT INTO routine_object(batch_id,object_id,node_id) VALUES (?,?,?)",
            [(key, row["id"], row["node_id"]) for row in exhibit_objects(db, state["story_id"])],
        )
        return key


def expire_staff_batch(db: sqlite3.Connection, staff_session: str, kind: str) -> None:
    db.execute(
        "UPDATE object_check SET state='expired' WHERE state='pending' AND batch_id IN ("
        " SELECT id FROM routine_batch WHERE staff_session=? AND kind=?)",
        (staff_session, kind),
    )
    db.execute("DELETE FROM routine_batch WHERE staff_session=? AND kind=?", (staff_session, kind))


def owned_batch(
    db: sqlite3.Connection, kind: str, key: str, account: str, staff_session: str, now: Moment,
) -> sqlite3.Row:
    batch: sqlite3.Row | None = db.execute(
        "SELECT * FROM routine_batch WHERE id=? AND kind=? AND account_id=? AND staff_session=?",
        (key, kind, account, staff_session),
    ).fetchone()
    if batch is None or not current_batch(db, batch, now):
        raise InterruptedCheck("The hub needs to finish a fresh check.")
    return batch


def current_batch(db: sqlite3.Connection, batch: sqlite3.Row, now: Moment) -> bool:
    state = installation(db)
    if (batch["boot"], batch["story_id"], batch["gate_rev"], batch["exhibit_session"]) != (
        now.boot, state["story_id"], state["gate_rev"], live_session(db),
    ):
        return False
    if batch["kind"] == "open" and (batch["settings_epoch"], batch["content_epoch"]) != (
        state["settings_epoch"], state["content_epoch"],
    ):
        return False
    expected = set(map(tuple, db.execute(
        "SELECT object_id,node_id FROM routine_object WHERE batch_id=?", (batch["id"],),
    )))
    return expected == {
        (row["id"], row["node_id"]) for row in exhibit_objects(db, state["story_id"])
    }


Dispatch = Callable[[str, str, Moment, str, int], str]


def tick(
    db: sqlite3.Connection, now: Moment, clock_recovery: bool, dispatch: Dispatch,
) -> None:
    runtime = db.execute("SELECT * FROM routine_runtime WHERE id=1").fetchone()
    if runtime is None or runtime["boot"] != now.boot or (
        now.mono_ms - runtime["tick_ms"] >= HUB_TICK_MS
        or runtime["clock_recovery"] != clock_recovery
    ):
        with mutation(db):
            if runtime is not None and (
                runtime["boot"] != now.boot or now.mono_ms - runtime["tick_ms"] > HUB_GRACE_MS
                or clock_recovery
            ):
                db.execute(
                    "DELETE FROM routine_batch WHERE completed_ms IS NULL OR boot!=?", (now.boot,),
                )
                db.execute("DELETE FROM gallery_coverage WHERE hub_boot!=?", (now.boot,))
            db.execute(
                "INSERT INTO routine_runtime VALUES (1,?,?,?) ON CONFLICT(id) DO UPDATE SET"
                " boot=excluded.boot,tick_ms=excluded.tick_ms,"
                " clock_recovery=excluded.clock_recovery",
                (now.boot, now.mono_ms, clock_recovery),
            )
    if clock_recovery:
        return
    batches = db.execute(
        "SELECT * FROM routine_batch WHERE boot=? AND completed_ms IS NULL ORDER BY start_ms,id",
        (now.boot,),
    ).fetchall()
    for batch in batches:
        _advance(db, batch, now, dispatch)


def _advance(db: sqlite3.Connection, batch: sqlite3.Row, now: Moment, dispatch: Dispatch) -> None:
    key = batch["id"]
    with mutation(db):
        if not db.execute("SELECT 1 FROM routine_batch WHERE id=?", (key,)).fetchone():
            return
        if not current_batch(db, batch, now):
            db.execute("DELETE FROM routine_batch WHERE id=?", (key,))
            return
        finished = now.mono_ms >= batch["deadline_ms"]
        if not finished and batch["kind"] == "open":
            waiting = pending_objects(db, key, now.boot)
            for row in waiting:
                if row["connection"] is None or row["scope"] == row["connection"]:
                    continue
                try:
                    check = dispatch(row["object_id"], "readiness", now, key, batch["deadline_ms"])
                except (ValueError, ConnectionError) as error:
                    record(
                        "check", "readiness_not_asked", "failed", error=error, repeats=True,
                        object=row["object_id"], batch=key,
                    )
                    continue
                db.execute(
                    "UPDATE routine_object SET check_id=? WHERE batch_id=? AND object_id=?",
                    (check, key, row["object_id"]),
                )
            finished = not waiting
        if finished:
            db.execute("UPDATE routine_batch SET completed_ms=? WHERE id=?", (now.mono_ms, key))


def pending_objects(db: sqlite3.Connection, key: str, boot: str) -> list[sqlite3.Row]:
    return db.execute(
        "SELECT r.object_id,c.scope,s.connection FROM routine_object r"
        " LEFT JOIN object_check c ON c.id=r.check_id"
        " LEFT JOIN node_state s ON s.node_id=r.node_id AND s.hub_boot=?"
        " WHERE r.batch_id=? AND r.node_id IS NOT NULL"
        " AND (c.state IS NULL OR c.state='pending' OR s.connection IS NOT c.scope)",
        (boot, key),
    ).fetchall()
