import fcntl
import http.client
import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

from hub import __version__
from hub.services import releases, versions
from hub.services.assets import sync_directory
from hub.services.releases import REPOSITORY, VERSION
from hub.services.restore_queue import pending as pending_restore
from hub.services.time import DAY_MS
from shared.incidents import record

RELEASES_API = "/repos/wunderkammer-labs/echotrace-whispering-objects/releases/latest"


@dataclass(frozen=True)
class Check:
    attempted_ms: int = 0
    checked_ms: int = 0
    version: str = ""
    error: str = ""

    @property
    def available(self) -> bool:
        try:
            return bool(
                not self.error and self.version
                and _version(self.version) > _version(__version__)
            )
        except (TypeError, ValueError):
            return False

    @property
    def notes_url(self) -> str:
        return f"{REPOSITORY}/releases/tag/v{self.version}" if self.available else ""

    def due(self, now_ms: int) -> bool:
        return not self.attempted_ms or not 0 <= now_ms - self.attempted_ms < DAY_MS


def _version(text: str) -> tuple[int, ...]:
    return versions.key(text)


def current(root: Path) -> Check:
    try:
        data = json.loads((root / "update-check.json").read_text(encoding="utf-8"))
        return Check(**data)
    except (FileNotFoundError, ValueError, TypeError):
        return Check()


def _fetch() -> str:
    client = http.client.HTTPSConnection("api.github.com", timeout=4)
    try:
        client.request(
            "GET", RELEASES_API,
            headers={"Accept": "application/vnd.github+json", "User-Agent": "echotrace",
                     "X-GitHub-Api-Version": "2026-03-10"},
        )
        response = client.getresponse()
        if response.status == 404:
            return ""
        if response.status != 200:
            raise ValueError("GitHub did not return a release.")
        payload = response.read(1_048_577)
        if len(payload) > 1_048_576:
            raise ValueError("The release information is too large.")
        release = json.loads(payload)
        if not isinstance(release, dict) or release.get("draft") is not False or (
            release.get("prerelease") is not False
        ):
            raise ValueError("GitHub did not return a stable release.")
        tag = release.get("tag_name")
        if not isinstance(tag, str) or not tag.startswith("v") or not VERSION.fullmatch(tag[1:]):
            raise ValueError("GitHub returned an unsupported release version.")
        if _version(tag[1:]) > _version(__version__):
            assets = release.get("assets")
            expected = f"echotrace-{tag[1:]}.zip"
            if not isinstance(assets, list) or not any(
                isinstance(asset, dict) and asset.get("name") == expected for asset in assets
            ):
                raise ValueError("The release file is missing.")
        return tag[1:]
    finally:
        client.close()


def check(root: Path, now_ms: int, *, force: bool = False) -> Check:
    lock = os.open(root / ".update-check.lock", os.O_RDONLY | os.O_CREAT, 0o640)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        previous = current(root)
        if pending_restore(root).exists() or (root / ".update" / "pending").exists():
            return previous
        if not force and not previous.due(now_ms):
            return previous
        try:
            if not releases.configured_repository():
                raise ValueError("The update source is not configured.")
            result = Check(now_ms, now_ms, _fetch())
        except (ValueError, OSError, http.client.HTTPException) as error:
            record("updates", "release_check", "failed", error=error)
            reason = str(error) if isinstance(error, ValueError) and not isinstance(
                error, (json.JSONDecodeError, UnicodeError),
            ) else "The hub couldn’t reach the release source."
            result = Check(now_ms, previous.checked_ms, previous.version, reason)
        _store(root, result)
        return result
    finally:
        os.close(lock)


def _store(root: Path, result: Check) -> None:
    with NamedTemporaryFile(dir=root, mode="w", encoding="utf-8", delete=False) as handle:
        path = Path(handle.name)
        try:
            os.fchmod(handle.fileno(), 0o640)
            json.dump(asdict(result), handle)
            handle.flush()
            os.fsync(handle.fileno())
            os.replace(path, root / "update-check.json")
            sync_directory(root)
        finally:
            path.unlink(missing_ok=True)
