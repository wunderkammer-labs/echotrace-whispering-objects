import errno
import os
import re
import shutil
import sqlite3
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import IO

CONTENT_ID = re.compile(r"[0-9a-f]{64}")


def sync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def asset_path(root: Path, digest: str) -> Path:
    if not CONTENT_ID.fullmatch(digest):
        raise ValueError("Invalid content digest")
    path = root / digest
    if path.is_symlink() or not path.is_file():
        raise ValueError("Content is unavailable")
    return path


def sha256_file(path: Path) -> str:
    checksum = sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(128 * 1024), b""):
            checksum.update(chunk)
    return checksum.hexdigest()


def write_asset(root: Path, source: IO[bytes], limit: int) -> tuple[str, int]:
    root.mkdir(parents=True, exist_ok=True, mode=0o750)
    if shutil.disk_usage(root).free < min(limit, 1_000_000):
        raise OSError(errno.ENOSPC, "The hub’s storage is full.")
    checksum = sha256()
    length = 0
    with NamedTemporaryFile(dir=root, prefix=".pending-", delete=False) as staged:
        temp = Path(staged.name)
        try:
            for chunk in iter(lambda: source.read(128 * 1024), b""):
                length += len(chunk)
                if length > limit:
                    raise ValueError("Asset exceeds its size limit")
                checksum.update(chunk)
                staged.write(chunk)
            staged.flush()
            os.fsync(staged.fileno())
            digest = checksum.hexdigest()
            destination = root / digest
            os.fchmod(staged.fileno(), 0o640)
            try:
                os.link(temp, destination)
            except FileExistsError:
                if sha256_file(asset_path(root, digest)) != digest:
                    raise ValueError("Existing content does not match its digest") from None
            sync_directory(root)
            return digest, length
        finally:
            temp.unlink(missing_ok=True)


def record_asset(db: sqlite3.Connection, digest: str, size: int, media: str, now_ms: int) -> None:
    db.execute(
        "INSERT INTO asset VALUES (?,?,?,?) ON CONFLICT(digest) DO NOTHING",
        (digest, size, media, now_ms),
    )
