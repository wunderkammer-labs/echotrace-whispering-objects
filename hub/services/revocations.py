import json
import sqlite3
from uuid import uuid4

from hub.services.time import Moment
from hub.services.visits import installation
from shared.mqtt_topics import fields, parse_topic, topic

NOTICE_MS = 120_000


def queue_close(db: sqlite3.Connection, now: Moment) -> None:
    state = installation(db)
    body = json.dumps({key: state[key] for key in ("gate_rev", "eligibility_epoch")})
    for (node,) in db.execute("SELECT node_id FROM node_state WHERE hub_boot=?", (now.boot,)):
        db.execute(
            "INSERT INTO publish_outbox VALUES (?,?,?,?,?)",
            (str(uuid4()), topic(node, "command/revoke"), body, now.boot, now.mono_ms + NOTICE_MS),
        )


def pending(db: sqlite3.Connection, now: Moment) -> list[tuple[str, str, dict[str, object]]]:
    db.execute(
        "DELETE FROM publish_outbox WHERE boot!=? OR expires_mono_ms<?", (now.boot, now.mono_ms)
    )
    gate = installation(db)["gate_rev"]
    result = []
    for row in db.execute("SELECT id,topic,payload FROM publish_outbox ORDER BY rowid").fetchall():
        node, _ = parse_topic(row["topic"])
        body = fields(json.loads(row["payload"]))
        if body.get("gate_rev") == gate:
            result.append((str(row["id"]), node, body))
        else:
            db.execute("DELETE FROM publish_outbox WHERE id=?", (row["id"],))
    return result


def reconciled(db: sqlite3.Connection, node: str) -> None:
    db.execute("DELETE FROM publish_outbox WHERE topic=?", (topic(node, "command/revoke"),))
