import sqlite3
from pathlib import Path

from hub.services.assets import asset_path


def snapshot(db: sqlite3.Connection, assets: Path, public_id: str) -> dict[str, object] | None:
    object_id = db.execute(
        """
        SELECT o.id FROM object o
        JOIN installation i ON i.story_id=o.story_id
        WHERE o.public_id=? AND o.role='mystery' AND o.removed_ms IS NULL
        """,
        (public_id,),
    ).fetchone()
    if object_id is None:
        return None
    opened = db.execute("SELECT is_open FROM installation WHERE id=1").fetchone()
    if opened is None or not opened["is_open"]:
        return {"state": "closed"}
    placed = db.execute(
        """
        SELECT p.selected_revision_id AS revision_id,p.selected_kind AS kind,
               p.selected_language_id AS language_id
        FROM placement_fact p JOIN object_node a ON a.node_id=p.node_id AND a.object_id=?
        WHERE p.removed_ms IS NULL AND p.outcome=p.selected_kind AND p.playback_id IS NOT NULL
        ORDER BY p.placed_ms DESC LIMIT 1
        """,
        (object_id["id"],),
    ).fetchone()
    if placed is None or placed["revision_id"] is None:
        return {"state": "waiting"}
    revision = db.execute(
        """
        SELECT r.transcript_digest AS digest,o.name AS owner_name
        FROM content_revision r JOIN object o ON o.id=r.object_id WHERE r.id=?
        """,
        (placed["revision_id"],),
    ).fetchone()
    language = db.execute(
        "SELECT name,tag,direction FROM language WHERE id=?", (placed["language_id"],)
    ).fetchone()
    digest = revision["digest"]
    path = None if digest is None else asset_path(assets, digest)
    if path is None or not path.exists():
        return None
    return {
        "state": "placed",
        "kind": placed["kind"],
        "text": path.read_text(encoding="utf-8"),
        "language": {
            "name": language["name"],
            "tag": language["tag"],
            "direction": language["direction"],
        },
        "owner": None if placed["kind"] == "conclusion" else revision["owner_name"],
    }
