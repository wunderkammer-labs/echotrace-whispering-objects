import hashlib
import json
import os
import re
import shutil
import stat
import zipfile
from collections.abc import Mapping
from pathlib import Path

from hub.services.assets import sync_directory

MAX_MANIFEST_BYTES = 1024 * 1024
CHUNK_BYTES = 1024 * 1024
SHA256 = re.compile(r"[0-9a-f]{64}")


class ArchiveError(ValueError):
    pass


def _entry_name(info: zipfile.ZipInfo) -> str:
    name = info.orig_filename
    mode = stat.S_IFMT(info.external_attr >> 16)
    if (
        name != info.filename
        or "\\" in name
        or ":" in name
        or any(part in ("", ".", "..") for part in name.split("/"))
        or any(ord(character) < 32 for character in name)
        or mode not in (0, stat.S_IFREG)
        or info.is_dir()
        or info.external_attr & 0x10
        or info.flag_bits & 1
    ):
        raise ArchiveError("The archive contains an unsupported entry.")
    return name


def entries(
    archive: zipfile.ZipFile, *, max_entries: int, max_bytes: int,
) -> dict[str, zipfile.ZipInfo]:
    found: dict[str, zipfile.ZipInfo] = {}
    total = 0
    for info in archive.infolist():
        name = _entry_name(info)
        total += info.file_size
        if len(found) >= max_entries or total > max_bytes:
            raise ArchiveError("The archive is too large.")
        if name in found:
            raise ArchiveError("The archive contains a duplicate entry.")
        found[name] = info
    for name in found:
        parent, separator, _ = name.rpartition("/")
        while separator:
            if parent in found:
                raise ArchiveError("The archive contains conflicting paths.")
            parent, separator, _ = parent.rpartition("/")
    return found


def read_manifest(archive: zipfile.ZipFile, entry: zipfile.ZipInfo) -> dict[str, object]:
    if entry.file_size > MAX_MANIFEST_BYTES:
        raise ArchiveError("The manifest is too large.")

    def unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise ArchiveError("The manifest contains duplicate fields.")
        return fields

    try:
        with archive.open(entry) as member:
            parsed = json.loads(
                member.read(MAX_MANIFEST_BYTES + 1), object_pairs_hook=unique_fields,
            )
    except (ValueError, zipfile.BadZipFile, NotImplementedError) as error:
        raise ArchiveError("The manifest is unreadable.") from error
    if not isinstance(parsed, dict):
        raise ArchiveError("The manifest is unreadable.")
    return parsed


def file_hashes(
    declared: object, members: Mapping[str, zipfile.ZipInfo], metadata: frozenset[str],
) -> dict[str, str]:
    if not isinstance(declared, dict) or declared.keys() != members.keys() - metadata:
        raise ArchiveError("The manifest does not match the archive.")
    if any(not isinstance(digest, str) or not SHA256.fullmatch(digest)
           for digest in declared.values()):
        raise ArchiveError("The manifest contains an invalid file hash.")
    return declared


def extract(
    archive: zipfile.ZipFile, members: Mapping[str, zipfile.ZipInfo],
    hashes: Mapping[str, str], destination: Path,
) -> None:
    if shutil.disk_usage(destination.parent).free < sum(members[name].file_size for name in hashes):
        raise ArchiveError("There is not enough space to extract this archive.")
    destination.mkdir(mode=0o700)
    directories = {destination}
    try:
        for name, expected in hashes.items():
            member = members[name]
            path = destination / name
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            directories.update(parent for parent in path.parents if destination in parent.parents)
            digest = hashlib.sha256()
            remaining = member.file_size
            with archive.open(member) as source, path.open("xb") as target:
                while chunk := source.read(CHUNK_BYTES):
                    remaining -= len(chunk)
                    if remaining < 0:
                        raise ArchiveError("An archive entry exceeds its declared size.")
                    target.write(chunk)
                    digest.update(chunk)
                if remaining or digest.hexdigest() != expected:
                    raise ArchiveError("An archive file failed verification.")
                target.flush()
                os.fsync(target.fileno())
        for directory in sorted(directories, key=lambda path: len(path.parts), reverse=True):
            sync_directory(directory)
        sync_directory(destination.parent)
    except BaseException:
        shutil.rmtree(destination)
        raise
