import sqlite3

from hub.db.store import mutation
from shared.mqtt_topics import NODE_ID, RESERVED_IDS

ROLES = frozenset({"whisper", "mystery", "combined"})


def enrol(
    db: sqlite3.Connection,
    node: str,
    role: str,
    release: str,
    credential: str,
    *,
    reauthorised: bool = False,
) -> None:
    if not NODE_ID.fullmatch(node) or node in RESERVED_IDS or role not in ROLES:
        raise ValueError("Invalid node enrolment")
    with mutation(db):
        prior = db.execute("SELECT revoked FROM node WHERE id=?", (node,)).fetchone()
        if prior is not None and not prior["revoked"]:
            raise ValueError("That node is already enrolled")
        if prior is not None and not reauthorised:
            raise ValueError("That device was revoked and needs explicit re-enrolment")
        db.execute(
            "INSERT INTO node(id,role,expected_release,credential_id) VALUES (?,?,?,?)"
            " ON CONFLICT(id) DO UPDATE SET role=excluded.role,"
            " expected_release=excluded.expected_release,"
            " credential_id=excluded.credential_id,revoked=0",
            (node, role, release, credential),
        )


def revoke(db: sqlite3.Connection, node: str) -> None:
    with mutation(db):
        changed = db.execute("UPDATE node SET revoked=1 WHERE id=? AND revoked=0", (node,)).rowcount
        if not changed:
            raise ValueError("That node is not enrolled")
        db.execute("DELETE FROM node_state WHERE node_id=?", (node,))
        db.execute(
            "UPDATE object_check SET state='expired' WHERE node_id=?"
            " AND state IN ('pending','playing')",
            (node,),
        )


def revoked_nodes(db: sqlite3.Connection) -> list[str]:
    return [row[0] for row in db.execute("SELECT id FROM node WHERE revoked=1 ORDER BY id")]
