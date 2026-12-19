import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from threading import BoundedSemaphore
from typing import IO
from uuid import uuid4

from hub.db.store import mutation
from hub.services.assets import CONTENT_ID, asset_path, record_asset, write_asset
from hub.services.time import Moment

PURPOSES = frozenset(("audio", "transcript", "picture"))
MEDIA_WORK = BoundedSemaphore(1)

REFERENCE_COLUMNS = (
    ("content_revision", "audio_digest"),
    ("content_revision", "transcript_digest"),
    ("content_revision", "murmur_digest"),
    ("object_picture", "asset_digest"),
    ("object_picture", "phone_digest"),
    ("earlier_story", "pdf_digest"),
    ("earlier_story", "csv_digest"),
    ("installation", "logo_digest"),
)


@dataclass(frozen=True, kw_only=True)
class StageRequest:
    account_id: str
    form_key: str
    purpose: str
    source: IO[bytes]
    name: str | None
    media_type: str
    limit: int
    ttl_ms: int
    replace: bool = False


def is_published_asset(db: sqlite3.Connection, digest: str) -> bool:
    for table, column in REFERENCE_COLUMNS:
        if db.execute(f"SELECT 1 FROM {table} WHERE {column}=? LIMIT 1", (digest,)).fetchone():
            return True
    return False


def _release(db: sqlite3.Connection, digest: str) -> bool:
    if is_published_asset(db, digest):
        return False
    if db.execute(
        "SELECT 1 FROM staged_asset WHERE digest=? OR phone_digest=? OR murmur_digest=? LIMIT 1",
        (digest, digest, digest),
    ).fetchone():
        return False
    db.execute("DELETE FROM asset WHERE digest=?", (digest,))
    return True


def _unlink(assets: Path, digest: str) -> None:
    try:
        asset_path(assets, digest).unlink()
    except ValueError:
        pass


def collect_released(db: sqlite3.Connection, assets: Path) -> None:
    if db.in_transaction or db.execute("SELECT 1 FROM released_asset LIMIT 1").fetchone() is None:
        return
    with mutation(db):
        for row in db.execute("SELECT digest FROM released_asset LIMIT 128").fetchall():
            digest = row["digest"]
            if not db.execute("SELECT 1 FROM asset WHERE digest=?", (digest,)).fetchone():
                _unlink(assets, digest)
            db.execute("DELETE FROM released_asset WHERE digest=?", (digest,))


def stage_asset(
    db: sqlite3.Connection,
    assets: Path,
    request: StageRequest,
    *,
    now: Moment,
) -> str:
    if request.purpose not in PURPOSES:
        raise ValueError("That file has no staging purpose.")
    sweep_expired(db, assets, now)
    staged_id = str(uuid4())
    with mutation(db):
        digest, size = write_asset(assets, request.source, request.limit)
        record_asset(db, digest, size, request.media_type, now.wall_ms)
        db.execute(
            "INSERT INTO staged_asset(id,account_id,form_key,purpose,digest,name,"
            "size_bytes,media_type,created_ms,expires_ms) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                staged_id,
                request.account_id,
                request.form_key,
                request.purpose,
                digest,
                request.name,
                size,
                request.media_type,
                now.wall_ms,
                now.wall_ms + request.ttl_ms,
            ),
        )
        if request.replace:
            _discard_rows(db, db.execute(
                "SELECT * FROM staged_asset WHERE account_id=? AND form_key=? AND id<>?",
                (request.account_id, request.form_key, staged_id),
            ).fetchall())
    collect_released(db, assets)
    return staged_id


def _discard_rows(
    db: sqlite3.Connection, rows: list[sqlite3.Row]
) -> None:
    db.executemany("DELETE FROM staged_asset WHERE id=?", [(row["id"],) for row in rows])
    digests = {
        row[key] for row in rows for key in ("digest", "phone_digest", "murmur_digest") if row[key]
    }
    for digest in digests:
        _release(db, digest)


def discard_staged(db: sqlite3.Connection, assets: Path, staged_id: str) -> None:
    with mutation(db):
        _discard_rows(
            db, db.execute("SELECT * FROM staged_asset WHERE id=?", (staged_id,)).fetchall()
        )
    collect_released(db, assets)


def discard_story_stages(db: sqlite3.Connection) -> None:
    rows = db.execute(
        "SELECT * FROM staged_asset WHERE form_key LIKE 'object:%'"
        " OR form_key LIKE 'object-add:%'"
    ).fetchall()
    _discard_rows(db, rows)


def discard_form(db: sqlite3.Connection, assets: Path, account_id: str, form_key: str) -> None:
    with mutation(db):
        _discard_rows(db, db.execute(
            "SELECT * FROM staged_asset WHERE account_id=? AND form_key=?",
            (account_id, form_key),
        ).fetchall())
    collect_released(db, assets)


def sweep_expired(db: sqlite3.Connection, assets: Path, now: Moment) -> int:
    if not db.execute("SELECT 1 FROM staged_asset WHERE expires_ms<=?", (now.wall_ms,)).fetchone():
        collect_released(db, assets)
        return 0
    with mutation(db):
        rows = db.execute(
            "SELECT * FROM staged_asset WHERE expires_ms<=?", (now.wall_ms,)
        ).fetchall()
        _discard_rows(db, rows)
    collect_released(db, assets)
    return len(rows)


def release_asset(db: sqlite3.Connection, assets: Path, digest: str | None) -> None:
    if digest:
        with mutation(db):
            _release(db, digest)
    collect_released(db, assets)


def sweep_orphans(db: sqlite3.Connection, assets: Path, now: Moment) -> None:
    if not assets.is_dir():
        return
    cutoff = (now.wall_ms - 60 * 60 * 1000) / 1000
    with os.scandir(assets) as entries:
        for entry in entries:
            if not (CONTENT_ID.fullmatch(entry.name) or entry.name.startswith(".pending-")):
                continue
            try:
                if not entry.is_file(follow_symlinks=False) or entry.stat().st_mtime >= cutoff:
                    continue
                with mutation(db):
                    present = db.execute(
                        "SELECT 1 FROM asset WHERE digest=?", (entry.name,)
                    ).fetchone()
                    file = Path(entry.path)
                    if present is None and file.stat().st_mtime < cutoff:
                        file.unlink()
            except FileNotFoundError:
                continue
