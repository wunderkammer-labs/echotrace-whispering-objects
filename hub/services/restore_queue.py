import json
import logging
import os
import shutil
import sqlite3
import time
import zipfile
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import IO
from uuid import UUID, uuid4

from hub import __version__
from hub.db.store import connect
from hub.services import archives, backup, release_fetch, releases, restore, software_update
from hub.services.assets import sha256_file, sync_directory
from hub.services.generation import Generations, write_text
from hub.services.time import Moment

MAX_AGE_SECONDS = 1_800
MAX_PENDING_UPLOADS = 4
LOG = logging.getLogger(__name__)


def pending(root: Path) -> Path:
    return root / ".restore" / "pending"


def _operation(root: Path, identifier: str) -> Path:
    if str(UUID(identifier)) != identifier:
        raise ValueError("Invalid restore operation.")
    return root / ".restore" / identifier


def stage(
    root: Path, stream: IO[bytes], zone: str | None = "UTC",
) -> tuple[str, dict[str, object]]:
    facts = restore.inspect_backup(stream, zone or "UTC")
    identifier, directory = reserve(root)
    try:
        file = directory / "backup.zip"
        copy_upload(stream, file, backup.MAX_BYTES)
        extracted = directory / "inspect"
        with file.open("rb") as handle:
            backup.extract(handle, extracted)
        with closing(connect(extracted / backup.DATABASE, readonly=True)) as saved:
            saved.execute("PRAGMA trusted_schema=OFF")
            backup.validate_database(saved)
            if not saved.execute(
                "SELECT 1 FROM staff_account WHERE role='administrator' AND active=1"
            ).fetchone():
                raise archives.ArchiveError("The backup has no active administrator.")
            made_ms = facts["made_ms"]
            if zone is None and isinstance(made_ms, int):
                facts["made"] = restore.made_text(made_ms, _saved_zone(saved))
        shutil.rmtree(extracted)
        write_text(directory / "facts.json", json.dumps(facts, sort_keys=True), mode=0o640)
        sync_directory(directory)
    except BaseException:
        shutil.rmtree(directory, ignore_errors=True)
        raise
    return identifier, facts


def _saved_zone(saved: sqlite3.Connection) -> str:
    row = saved.execute("SELECT timezone FROM installation WHERE id=1").fetchone()
    return str(row[0]) if row is not None and row[0] else "UTC"


def reserve(root: Path) -> tuple[str, Path]:
    home = pending(root).parent
    home.mkdir(mode=0o2770, exist_ok=True)
    home.chmod(0o2770)
    now = time.time()
    if not pending(root).exists():
        for old in home.iterdir():
            if old.is_dir() and now - old.stat().st_mtime > MAX_AGE_SECONDS:
                shutil.rmtree(old, ignore_errors=True)
    if sum(entry.is_dir() for entry in home.iterdir()) >= MAX_PENDING_UPLOADS:
        raise ValueError("Too many backups are waiting to be restored.")
    identifier = str(uuid4())
    directory = _operation(root, identifier)
    directory.mkdir(mode=0o2770)
    directory.chmod(0o2770)
    return identifier, directory


def copy_upload(stream: IO[bytes], file: Path, limit: int) -> None:
    total = 0
    stream.seek(0)
    with file.open("xb") as handle:
        os.fchmod(handle.fileno(), 0o640)
        while data := stream.read(archives.CHUNK_BYTES):
            total += len(data)
            if total > limit:
                raise archives.ArchiveError("The file is too large.")
            handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def stage_update(
    root: Path, stream: IO[bytes], filename: str = "",
) -> tuple[str, str, str]:
    identifier, directory = reserve(root)
    try:
        release = directory / software_update.ARCHIVE
        copy_upload(stream, release, releases.MAX_BYTES)
        with TemporaryDirectory(dir=directory) as inspected, release.open("rb") as handle:
            version = software_update.inspect(handle, Path(inspected) / "package")
        digest = sha256_file(release)
        write_text(
            directory / "facts.json",
            json.dumps({"version": version, "filename": filename}, sort_keys=True),
            mode=0o640,
        )
        sync_directory(directory)
    except BaseException:
        shutil.rmtree(directory, ignore_errors=True)
        raise
    return identifier, version, digest


def confirm(
    root: Path, identifier: str, generation: str, *, actor: str | None = None,
    version: str | None = None, sha256: str | None = None, online: bool = False,
    details: dict[str, object] | None = None,
) -> None:
    directory = _operation(root, identifier)
    result = directory / "result"
    if result.exists() or status(root, identifier) == "preparing":
        return
    archive = software_update.ARCHIVE if version else "backup.zip"
    if not online and not (directory / archive).is_file():
        raise ValueError("Choose the file again.")
    request = directory / "request"
    payload = {
        "id": identifier, "generation": generation, "started": time.time(),
        "actor": actor, "version": version, "sha256": sha256, "online": online,
        "details": details or {},
    }
    try:
        with request.open("x") as handle:
            os.fchmod(handle.fileno(), 0o640)
            json.dump(payload, handle)
            handle.flush()
            os.fsync(handle.fileno())
    except FileExistsError:
        pass
    try:
        os.link(request, pending(root))
    except FileExistsError:
        if status(root, identifier) != "preparing":
            raise ValueError("A restore is already in progress.") from None
    sync_directory(pending(root).parent)


def _request(root: Path) -> dict[str, object] | None:
    try:
        parsed = json.loads(pending(root).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    if not isinstance(parsed, dict):
        raise ValueError("The pending restore record is invalid.")
    return parsed


def active(root: Path) -> str | None:
    request = _request(root)
    return str(request["id"]) if request else None


def operation(root: Path, identifier: str) -> dict[str, object]:
    request = _operation(root, identifier) / "request"
    try:
        parsed = json.loads(request.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def facts(root: Path, identifier: str) -> dict[str, object]:
    path = _operation(root, identifier) / "facts.json"
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def reason(root: Path, identifier: str) -> str:
    return "update" if operation(root, identifier).get("version") else "restore"


def last_update_failed(root: Path) -> bool:
    try:
        return (pending(root).parent / "update-result").read_text().strip() == "failed"
    except FileNotFoundError:
        return False


def status(root: Path, identifier: str) -> str:
    directory = _operation(root, identifier)
    try:
        return (directory / "result").read_text(encoding="ascii").strip()
    except FileNotFoundError:
        request = _request(root)
        return "preparing" if request and request.get("id") == identifier else "unknown"


def process(
    root: Path, now: Moment, restart_web: Callable[[], bool] = lambda: True,
) -> bool:
    request = _request(root)
    if request is None:
        return False
    identifier = str(request["id"])
    directory = _operation(root, identifier)
    version = request.get("version")
    actor = request.get("actor")
    actor = actor if isinstance(actor, str) else None
    archive = directory / (software_update.ARCHIVE if version else "backup.zip")
    store = Generations(root)
    selected = store.selected()
    result = "complete"
    if selected != identifier:
        try:
            if selected != request["generation"]:
                raise ValueError("The installation changed before the operation.")
            if (store.directory / identifier).exists():
                with store.maintenance():
                    store.discard(identifier)
            if isinstance(version, str):
                if request.get("online"):
                    release_fetch.acquire(version, archive)
                elif sha256_file(archive) != request["sha256"]:
                    raise ValueError("The selected release has changed.")
                software_update.apply(root, archive, identifier, version, now, actor, restart_web)
            else:
                restore.apply(root, archive, now, identifier, actor)
        except BlockingIOError:
            raise
        except (OSError, ValueError, KeyError, sqlite3.Error, zipfile.BadZipFile):
            LOG.exception("The pending maintenance operation was refused")
            result = "failed"
            if version:
                software_update.failed(
                    root, now, identifier, actor, version if isinstance(version, str) else None,
                )
    receipt = directory / "result.tmp"
    with receipt.open("w") as handle:
        os.fchmod(handle.fileno(), 0o640)
        handle.write(result + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    receipt.replace(directory / "result")
    sync_directory(directory)
    update_result = pending(root).parent / "update-result"
    if version:
        write_text(update_result, result + "\n", mode=0o640)
    else:
        update_result.unlink(missing_ok=True)
    pending(root).unlink()
    sync_directory(pending(root).parent)
    archive.unlink(missing_ok=True)
    return result == "complete" and isinstance(version, str) and version != __version__
