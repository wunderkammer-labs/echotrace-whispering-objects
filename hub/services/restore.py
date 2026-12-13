import json
import re
import zipfile
from datetime import datetime, timezone
from typing import IO

from hub import __version__

MANIFEST_ENTRY = "backup.json"


class RestoreRefused(ValueError):
    def __init__(self, reason: str, backup_version: str = "") -> None:
        super().__init__(reason)
        self.reason = reason
        self.backup_version = backup_version


def current_version() -> str:
    return __version__


def _version(value: object) -> tuple[int, ...]:
    if not isinstance(value, str) or not re.fullmatch(r"\d+(\.\d+){0,2}", value):
        raise RestoreRefused("incomplete")
    parts = [int(part) for part in value.split(".")]
    return tuple(parts + [0] * (3 - len(parts)))


def inspect_backup(upload: IO[bytes]) -> dict[str, object]:
    try:
        with zipfile.ZipFile(upload) as archive:
            manifest = json.loads(archive.read(MANIFEST_ENTRY))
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
    made = datetime.fromtimestamp(made_ms / 1000, timezone.utc)
    return {
        "story": manifest["story"],
        "made": f"{made:%B} {made.day}, {made:%Y}",
        "version": version,
    }


def refused_message(reason: str, backup_version: str = "") -> str:
    if reason == "incomplete":
        return "This file isn’t a complete echotrace backup. Choose another file."
    return (
        f"This backup is from version {backup_version}, newer than this hub’s"
        f" {current_version()}. Create the administrator account, update the hub on"
        " System, then restore the backup there."
    )


RESTORE_FAILED_MESSAGE = "The restore didn’t finish. Nothing was changed. Try the backup again."
