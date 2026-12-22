import sqlite3
from dataclasses import dataclass

from hub.db.store import mutation
from hub.services.device_log import write as log_device
from hub.services.registry import EARLY_MS
from hub.services.routine_checks import CHECK_MS
from hub.services.time import Moment
from hub.services.visits import digest_request, installation
from shared.mqtt_topics import Envelope, fields, identifier, integer


@dataclass(frozen=True)
class Outstanding:
    token_id: str
    generation: int
    number: str
    object_name: str | None


def fresh(now: Moment, observed_ms: int) -> bool:
    return -EARLY_MS <= now.mono_ms - observed_ms <= CHECK_MS


def observe(db: sqlite3.Connection, packet: Envelope, node: sqlite3.Row, now: Moment) -> None:
    samples = packet.body.get("gallery")
    if not isinstance(samples, list) or len(samples) > 128 or node["object_id"] is None:
        return
    with mutation(db):
        current = installation(db)
        if not current["is_open"] or packet.body.get("gate_rev") != current["gate_rev"]:
            return
        live = db.execute(
            "SELECT DISTINCT b.exhibit_session FROM routine_batch b"
            " JOIN exhibit_session s ON s.id=b.exhibit_session AND s.close_reason IS NULL"
            " JOIN routine_object r ON r.batch_id=b.id"
            " JOIN object o ON o.id=r.object_id AND o.story_id=b.story_id AND o.removed_ms IS NULL"
            " WHERE b.kind='close' AND b.boot=? AND b.gate_rev=? AND r.object_id=? AND r.node_id=?",
            (now.boot, current["gate_rev"], node["object_id"], packet.producer),
        ).fetchone()
        if live is None:
            return
        try:
            sent = integer(packet.body.get("sent_ms"))
        except ValueError:
            return
        offset = node["anchor_hub_ms"] - node["anchor_node_ms"]
        received_sample = sent + offset
        if sent < node["anchor_node_ms"] or not fresh(now, received_sample):
            return
        _coverage(db, node, live[0], now, min(received_sample, now.mono_ms))
        for item in samples:
            try:
                sample = fields(item)
                observed = integer(
                    sample.get("at_ms"), minimum=node["anchor_node_ms"], maximum=sent,
                )
                observed += offset
                if fresh(now, observed):
                    _sighting(db, node["object_id"], sample, min(observed, now.mono_ms), now)
            except ValueError:
                continue


def _coverage(
    db: sqlite3.Connection, node: sqlite3.Row, session: str, now: Moment, observed: int,
) -> None:
    db.execute(
        "DELETE FROM gallery_coverage WHERE object_id=? AND"
        " (session_id!=? OR node_id!=? OR connection!=? OR hub_boot!=?)",
        (node["object_id"], session, node["node_id"], node["connection"], now.boot),
    )
    db.execute(
        "INSERT INTO gallery_coverage VALUES (?,?,?,?,?,?) ON CONFLICT(object_id) DO UPDATE SET"
        " observed_ms=max(gallery_coverage.observed_ms,excluded.observed_ms)",
        (node["object_id"], session, node["node_id"], node["connection"], now.boot, observed),
    )
    db.execute(
        "UPDATE routine_object SET covered=1 WHERE object_id=? AND node_id=? AND covered=0"
        " AND batch_id IN (SELECT id FROM routine_batch WHERE kind='close' AND boot=?"
        " AND exhibit_session=? AND start_ms<=? AND deadline_ms>=?)",
        (node["object_id"], node["node_id"], now.boot, session, observed, now.mono_ms),
    )


def _sighting(
    db: sqlite3.Connection, object_id: str, sample: dict[str, object], observed: int, now: Moment,
) -> None:
    journey = identifier(sample.get("journey"))
    generation = integer(sample.get("generation"))
    wall_ms = now.wall_ms - (now.mono_ms - observed)
    first_sighting = db.execute(
        "SELECT 1 FROM gallery_sighting WHERE object_id=? AND journey_id=?",
        (object_id, journey),
    ).fetchone() is None
    db.execute(
        """
        INSERT INTO gallery_sighting(object_id,journey_id,generation,observed_ms)
        SELECT ?,v.journey_id,v.generation,? FROM active_visit v
        JOIN journey j ON j.id=v.journey_id JOIN installation i ON i.story_id=j.story_id
        JOIN token t ON t.id=v.token_id AND t.state='out' AND t.generation=v.generation
        WHERE v.journey_id=? AND v.generation=?
          AND ((j.checkout_boot=? AND j.checkout_mono_ms<=?)
               OR (j.checkout_boot!=? AND j.checkout_ms<=?))
        ON CONFLICT(object_id,journey_id) DO UPDATE SET
          observed_ms=max(gallery_sighting.observed_ms,excluded.observed_ms)
        """,
        (object_id, observed, journey, generation, now.boot, observed, now.boot, wall_ms),
    )
    token = db.execute(
        "SELECT t.number FROM active_visit v JOIN token t ON t.id=v.token_id"
        " WHERE v.journey_id=? AND v.generation=? AND t.state='out'",
        (journey, generation),
    ).fetchone()
    if token is not None and first_sighting:
        named = db.execute("SELECT name FROM object WHERE id=?", (object_id,)).fetchone()
        log_device(
            db, f"Token {token['number']}", "Information", "token_detected",
            f"seen near {named['name'] if named else 'an object'}", now,
        )


def outstanding(db: sqlite3.Connection, session: str, now: Moment) -> list[Outstanding]:
    return [Outstanding(*row) for row in db.execute(
        """
        SELECT t.id,t.generation,t.number,(
            SELECT o.name FROM gallery_sighting s
            JOIN gallery_coverage c ON c.object_id=s.object_id
            JOIN object o ON o.id=c.object_id AND o.removed_ms IS NULL
            JOIN object_node a ON a.node_id=c.node_id AND a.object_id=c.object_id
            JOIN node_state n ON n.node_id=c.node_id AND n.connection=c.connection
              AND n.hub_boot=c.hub_boot
            JOIN node ON node.id=c.node_id AND node.revoked=0
            JOIN installation i ON i.story_id=o.story_id
            WHERE s.journey_id=v.journey_id AND s.generation=v.generation AND c.session_id=?
              AND c.hub_boot=? AND s.observed_ms BETWEEN ? AND ?
            ORDER BY s.observed_ms DESC,o.position,o.id LIMIT 1
        ) FROM token t LEFT JOIN active_visit v ON v.token_id=t.id AND v.generation=t.generation
        WHERE t.state='out' ORDER BY t.number,t.id
        """,
        (session, now.boot, now.mono_ms - CHECK_MS, now.mono_ms),
    )]


def outcome_key(session: str, tokens: list[Outstanding]) -> str:
    return digest_request((session, [
        (token.token_id, token.generation, token.object_name is not None) for token in tokens
    ]))
