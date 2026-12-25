import json
import os
import re
import sqlite3
import zipfile
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from typing import IO

from hub import __version__, export_job
from hub.db.store import MIGRATIONS, connect, migrate, mutation
from hub.services import archives
from hub.services.assets import asset_path, sha256_file, sync_directory

FORMAT = 1
DATABASE = "hub.db"
MANIFEST = "backup.json"
MAX_ENTRIES = 8192
MAX_BYTES = 8 * 1024**3
ASSET_ENTRY = re.compile(r"assets/([0-9a-f]{64})")
CONTENT_ASSETS = """
    SELECT audio_digest AS digest FROM content_revision
    UNION SELECT transcript_digest FROM content_revision
    UNION SELECT murmur_digest FROM content_revision
    UNION SELECT asset_digest FROM object_picture
    UNION SELECT phone_digest FROM object_picture
    UNION SELECT pdf_digest FROM earlier_story
    UNION SELECT csv_digest FROM earlier_story
    UNION SELECT logo_digest FROM installation
"""
TRANSIENT = (
    "device_log", "staff_session", "staff_operation", "ingest_receipt",
    "publish_outbox", "node_state", "staff_test", "object_check", "staged_asset",
    "released_asset", "beacon_sighting", "pairing_attempt", "pending_tag",
    "routine_batch", "routine_runtime", "gallery_coverage", "gallery_sighting",
    "object_join", "diagnostic_record", "diagnostic_session", "system_log",
    "device_snapshot",
)


def _content(db: sqlite3.Connection) -> set[str]:
    return {row["digest"] for row in db.execute(CONTENT_ASSETS) if row["digest"] is not None}


def create(generation: Path, destination: Path, now_ms: int) -> None:
    with TemporaryDirectory(dir=destination.parent, prefix=".backup-") as staging:
        database = Path(staging) / DATABASE
        export_job.snapshot(generation / DATABASE, database)
        with closing(connect(database)) as saved, mutation(saved):
            for table in TRANSIENT:
                saved.execute(f"DELETE FROM {table}")
            saved.execute(
                f"DELETE FROM asset WHERE digest NOT IN ({CONTENT_ASSETS} EXCEPT SELECT NULL)"
            )
            saved.execute("DELETE FROM released_asset")
            story = saved.execute(
                "SELECT name FROM story JOIN installation ON story.id=installation.story_id"
            ).fetchone()
            files = {
                f"assets/{digest}": asset_path(generation / "assets", digest)
                for digest in sorted(_content(saved))
            }
        with closing(connect(database)) as saved:
            saved.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            saved.execute("VACUUM")
        files[DATABASE] = database
        hashes = {name: sha256_file(file) for name, file in files.items()}
        if any(hashes[name] != name.removeprefix("assets/") for name in files if name != DATABASE):
            raise archives.ArchiveError("A story file failed verification.")
        size = sum(path.stat().st_size for path in files.values())
        if len(files) >= MAX_ENTRIES or size > MAX_BYTES:
            raise archives.ArchiveError("The backup is too large.")
        manifest = {
            "format": FORMAT, "made_ms": now_ms, "version": __version__,
            "story": story["name"] if story is not None else "No story",
            "files": hashes,
        }
        _write(destination, files, manifest)


def _write(destination: Path, files: dict[str, Path], manifest: dict[str, object]) -> None:
    with NamedTemporaryFile(dir=destination.parent, delete=False) as handle:
        temporary = Path(handle.name)
    try:
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(MANIFEST, json.dumps(manifest, sort_keys=True))
            for name, path in files.items():
                archive.write(path, name)
        with temporary.open("rb") as stream:
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
        sync_directory(destination.parent)
    finally:
        temporary.unlink(missing_ok=True)


def extract(source: IO[bytes], destination: Path) -> None:
    with zipfile.ZipFile(source) as archive:
        members = archives.entries(archive, max_entries=MAX_ENTRIES, max_bytes=MAX_BYTES)
        manifest = archives.read_manifest(archive, members[MANIFEST])
        hashes = archives.file_hashes(manifest.get("files"), members, frozenset({MANIFEST}))
        if manifest.get("format") != FORMAT or DATABASE not in hashes:
            raise archives.ArchiveError("This backup format is incomplete or unsupported.")
        for name, digest in hashes.items():
            if name == DATABASE:
                continue
            match = ASSET_ENTRY.fullmatch(name)
            if not match or match[1] != digest:
                raise archives.ArchiveError("The backup contains an invalid story file.")
        archives.extract(archive, members, hashes, destination)


def validate_database(db: sqlite3.Connection) -> None:
    maximum = db.execute("PRAGMA user_version").fetchone()[0]
    migrations = tuple(step for step in MIGRATIONS if step.version <= maximum)
    if not migrations or migrations[-1].version != maximum:
        raise archives.ArchiveError("The backup database version is unsupported.")
    schema = (
        "SELECT type,name,tbl_name,sql FROM sqlite_schema"
        " WHERE name NOT LIKE 'sqlite_%' ORDER BY name"
    )
    with closing(sqlite3.connect(":memory:", isolation_level=None)) as reference:
        migrate(reference, migrations)
        if [tuple(row) for row in db.execute(schema)] != reference.execute(schema).fetchall():
            raise archives.ArchiveError("The backup database schema is invalid.")
    recorded = [tuple(row) for row in db.execute(
        "SELECT version,sha256 FROM schema_migration ORDER BY version"
    )]
    if recorded != [(step.version, step.digest) for step in migrations]:
        raise archives.ArchiveError("The backup database migration history is invalid.")
    if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
        raise archives.ArchiveError("The backup database is damaged.")
    if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise archives.ArchiveError("The backup database has missing records.")
