import io
import json
import zipfile
from datetime import datetime, timezone

from hub import __version__

MANIFEST_ENTRY = "backup.json"


class RestoreRefused(ValueError):
    def __init__(self, reason: str, backup_version: str = "") -> None:
        super().__init__(reason)
        self.reason = reason
        self.backup_version = backup_version


def current_version() -> str:
    return __version__


def _tuple(value: str) -> tuple[int, int, int]:
    parts = value.split(".")
    while len(parts) < 3:
        parts.append("0")
    return tuple(int(part) for part in parts[:3])  # type: ignore[return-value]


def inspect_backup(data: bytes) -> dict[str, object]:
    """Read a backup's facts. Phase 11 applies a restore; here a file is only inspected."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            manifest = json.loads(archive.read(MANIFEST_ENTRY))
    except (zipfile.BadZipFile, KeyError, ValueError) as error:
        raise RestoreRefused("incomplete") from error
    missing = {"story", "made_ms", "version"} - manifest.keys()
    if missing:
        raise RestoreRefused("incomplete")
    if _tuple(str(manifest["version"])) > _tuple(current_version()):
        raise RestoreRefused("newer", str(manifest["version"]))
    made = datetime.fromtimestamp(int(manifest["made_ms"]) / 1000, timezone.utc)
    return {
        "story": str(manifest["story"]),
        "made": f"{made:%B} {made.day}, {made:%Y}",
        "version": str(manifest["version"]),
    }


def refused_message(reason: str, backup_version: str = "") -> str:
    if reason == "incomplete":
        return "This file isn't a complete echotrace backup. Choose another file."
    return (
        f"This backup is from version {backup_version}, newer than this hub's"
        f" {current_version()}. Create the administrator account, update the hub on"
        " System, then restore the backup there."
    )


RESTORE_FAILED_MESSAGE = "The restore didn't finish. Nothing was changed. Try the backup again."
