import os
import sqlite3
import zipfile
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import IO
from uuid import uuid4

from hub import __version__
from hub.db.store import connect, migrate, mutation, open_current
from hub.services import archives, backup, incident_log, versions
from hub.services.activity import log_activity
from hub.services.assets import sync_directory
from hub.services.generation import Generations, prepare_restore
from hub.services.time import Moment, local_moment
from hub.services.visits import installation

MANIFEST_ENTRY = backup.MANIFEST


class RestoreRefused(ValueError):
    def __init__(self, reason: str, backup_version: str = "") -> None:
        super().__init__(reason)
        self.reason = reason
        self.backup_version = backup_version


def current_version() -> str:
    return __version__


def _version(value: object) -> tuple[int, ...]:
    if not isinstance(value, str):
        raise RestoreRefused("incomplete")
    try:
        return versions.key(value, loose=True)
    except ValueError as error:
        raise RestoreRefused("incomplete") from error


def inspect_backup(upload: IO[bytes], zone: str = "UTC") -> dict[str, object]:
    try:
        with zipfile.ZipFile(upload) as archive:
            members = archives.entries(
                archive, max_entries=backup.MAX_ENTRIES, max_bytes=backup.MAX_BYTES,
            )
            manifest = archives.read_manifest(archive, members[MANIFEST_ENTRY])
    except (zipfile.BadZipFile, KeyError, ValueError, OSError) as error:
        raise RestoreRefused("incomplete") from error
    if not isinstance(manifest, dict) or not isinstance(manifest.get("story"), str):
        raise RestoreRefused("incomplete")
    made_ms = manifest.get("made_ms")
    if not isinstance(made_ms, int) or isinstance(made_ms, bool) or made_ms < 0:
        raise RestoreRefused("incomplete")
    version = manifest.get("version")
    if _version(version) > _version(current_version()):
        raise RestoreRefused("newer", str(version))
    try:
        made = local_moment(made_ms, zone)
    except (OverflowError, OSError, ValueError, KeyError) as error:
        raise RestoreRefused("incomplete") from error
    version_label = str(version)
    if _version(version) < _version(current_version()):
        version_label = (
            f"{version}, brought up to {current_version()} as it is restored"
        )
    return {
        "story": manifest["story"],
        "made": _made_text(made),
        "made_ms": made_ms,
        "version": version,
        "version_label": version_label,
    }


def made_text(made_ms: int, zone: str) -> str:
    try:
        return _made_text(local_moment(made_ms, zone))
    except (OverflowError, OSError, ValueError, KeyError):
        return _made_text(local_moment(made_ms, "UTC"))


def _made_text(made: datetime) -> str:
    suffix = "am" if made.hour < 12 else "pm"
    return f"{made:%B} {made.day}, {made:%Y}, {made.hour % 12 or 12}:{made:%M} {suffix}"


def refused_message(reason: str, backup_version: str = "") -> str:
    if reason == "incomplete":
        return "This file isn’t a complete echotrace backup. Choose another file."
    return (
        f"This backup is from version {backup_version}, newer than this hub’s"
        f" {current_version()}. Create the administrator account, update the hub on"
        " System, then restore the backup there."
    )


RESTORE_FAILED_MESSAGE = "The restore didn’t finish. Nothing was changed. Try the backup again."


def apply(
    root: Path, source: Path, now: Moment, operation: str, actor: str | None = None,
) -> None:
    generations = Generations(root)
    with source.open("rb") as upload:
        made_ms = inspect_backup(upload)["made_ms"]

    def prepare(old: Path, target: Path) -> None:
        with closing(connect(old / backup.DATABASE, readonly=True)) as previous:
            prior = installation(previous)
            if prior["is_open"]:
                raise ValueError("Close the exhibit before restoring a backup.")
            enrolled = {
                (row["id"], row["credential_id"]) for row in previous.execute(
                    "SELECT id,credential_id FROM node WHERE revoked=0"
                )
            }
            actor_name = ""
            if actor:
                person = previous.execute(
                    "SELECT full_name FROM staff_account WHERE id=?", (actor,),
                ).fetchone()
                actor_name = str(person["full_name"]) if person is not None else ""
        with source.open("rb") as upload:
            backup.extract(upload, target)
        runtime = old / "runtime"
        if runtime.exists() or runtime.is_symlink():
            if not (runtime / "bin" / "python").is_file():
                raise ValueError("The current hub runtime is unavailable.")
            (target / "runtime").symlink_to(
                os.path.relpath(runtime.resolve(strict=True), target), target_is_directory=True,
            )
        with closing(connect(target / backup.DATABASE)) as staged:
            staged.execute("PRAGMA trusted_schema=OFF")
            backup.validate_database(staged)
            migrate(staged)
            if not staged.execute(
                "SELECT 1 FROM staff_account WHERE role='administrator' AND active=1"
            ).fetchone():
                raise ValueError("The backup has no active administrator.")
            _validate_assets(staged, target)
            incident_log.carry(old / backup.DATABASE, staged)
            with mutation(staged):
                staged.execute(
                    "UPDATE installation SET installation_id=?,clock_confirmed=?,"
                    " confirmed_os_boot=?,last_confirmed_ms=? WHERE id=1",
                    (prior["installation_id"], prior["clock_confirmed"],
                     prior["confirmed_os_boot"], prior["last_confirmed_ms"]),
                )
                nodes = staged.execute("SELECT id,credential_id FROM node WHERE revoked=0")
                revoked = [(row["id"],) for row in nodes
                           if (row["id"], row["credential_id"]) not in enrolled]
                staged.executemany("UPDATE node SET revoked=1 WHERE id=?", revoked)
                staged.execute("DELETE FROM object_join")
                prepare_restore(staged, str(uuid4()), now)
                restored_actor = (
                    actor if actor and staged.execute(
                        "SELECT 1 FROM staff_account WHERE id=?", (actor,),
                    ).fetchone() else None
                )
                log_activity(
                    staged, now.wall_ms, "backup_restored",
                    {
                        "operation": operation, "actor": actor, "actor_name": actor_name,
                        "backup_made_ms": made_ms,
                    },
                    actor_id=restored_actor,
                )
            staged.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        target.chmod(0o2770)
        (target / backup.DATABASE).chmod(0o660)
        for item in (target / "assets").glob("*"):
            item.chmod(0o640)
        (target / "assets").chmod(0o2770)
        sync_directory(target)

    generations.activate(operation, prepare, _healthy, _healthy)


def _validate_assets(db: sqlite3.Connection, root: Path) -> None:
    assets = root / "assets"
    assets.mkdir(exist_ok=True)
    found = {path.name for path in assets.iterdir()}
    expected = {row[0] for row in db.execute("SELECT digest FROM asset")}
    if found != expected:
        raise archives.ArchiveError("The backup is missing story files.")


def _healthy(root: Path) -> None:
    with closing(connect(root / backup.DATABASE, readonly=True)) as db:
        open_current(db)
        if installation(db)["is_open"] or db.execute("SELECT 1 FROM active_visit").fetchone():
            raise ValueError("The restored installation must start closed.")
