import json
import logging
import os
import shutil
import subprocess
import sys
import zipfile
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory

from hub.services import archives, offline_runtime, releases, versions
from hub.services.assets import sync_directory
from hub.services.generation import Generations

LOG = logging.getLogger(__name__)

HOST_VERSION = Path("/etc/echotrace/host-version")
HOST_RUNTIME = Path("/usr/lib/echotrace/host-runtime")
SYSTEMD = "/etc/systemd/system"
JOURNAL_FILE = "echotrace-journal.conf"
JOURNAL_SERVICES = ("systemd-journald.service", "systemd-journal-flush.service")
JOURNAL = ("/etc/systemd/journald.conf.d/60-echotrace.conf", 0o644)
HUB_SERVICE = "echotrace-host-files.service"
STATE_ROOT = Path("/var/lib/echotrace")
HUB_UNITS = (
    HUB_SERVICE, "echotrace-first-boot.service", "echotrace-broker.service",
    "echotrace-core.service",
    "echotrace-web.service", "echotrace-media.service", "echotrace-host-recovery.service",
    "echotrace-ssh-recovery.service", "echotrace-logs.socket", "echotrace-logs.service",
)
NODE_UNITS = (
    "echotrace-node.service", "echotrace-node-first-boot.service",
    "echotrace-node-update.service", "echotrace-node-update.path",
)
TARGETS: dict[str, dict[str, tuple[str, int]]] = {
    "hub": {
        **{unit: (f"{SYSTEMD}/{unit}", 0o644) for unit in HUB_UNITS},
        "launch": ("/usr/lib/echotrace/launch", 0o755),
        "sshd-recovery.conf": ("/etc/echotrace/sshd-recovery.conf", 0o644),
        "nginx-echotrace.conf": (f"{SYSTEMD}/nginx.service.d/echotrace.conf", 0o644),
        JOURNAL_FILE: JOURNAL,
    },
    "node": {
        **{unit: (f"{SYSTEMD}/{unit}", 0o644) for unit in NODE_UNITS},
        "launch": ("/usr/lib/echotrace/launch", 0o755),
        JOURNAL_FILE: JOURNAL,
    },
}
RESTARTS = {
    "hub": {
        "echotrace-broker.service": "echotrace-broker.service",
        "echotrace-media.service": "echotrace-media.service",
        "echotrace-ssh-recovery.service": "echotrace-ssh-recovery.service",
        "sshd-recovery.conf": "echotrace-ssh-recovery.service",
        "nginx-echotrace.conf": "nginx.service",
        "echotrace-web.service": "echotrace-web.service",
        "echotrace-core.service": "echotrace-core.service",
        "echotrace-logs.socket": "echotrace-logs.socket",
    },
    "node": {
        "echotrace-node-update.path": "echotrace-node-update.path",
    },
}
ENABLED = {"hub": ("echotrace-logs.socket",), "node": ("echotrace-node-update.path",)}
ALWAYS = {
    "hub": ("nginx.service", "echotrace-media.service", "echotrace-host-recovery.service"),
    "node": (),
}
Systemctl = Callable[[list[str]], None]


def systemctl(arguments: list[str]) -> None:
    subprocess.run(["systemctl", *arguments], check=False, timeout=60,
                   stdin=subprocess.DEVNULL, capture_output=True)


UNLOCKED_ACCOUNTS = {"hub": ("echotrace-recovery",), "node": ()}


def unlock_accounts(role: str) -> None:
    for account in UNLOCKED_ACCOUNTS[role]:
        subprocess.run(["usermod", "-p", "*", account], check=True, timeout=60,
                       stdin=subprocess.DEVNULL, capture_output=True)


def stage(deployment: Path, inputs: Path) -> None:
    for role, targets in TARGETS.items():
        host = inputs / role / "host"
        shutil.rmtree(host, ignore_errors=True)
        host.mkdir(parents=True)
        for name in targets:
            shutil.copyfile(deployment / name, host / name)


def installed_version(path: Path = HOST_VERSION) -> str:
    try:
        value = path.read_text().strip()
        versions.key(value)
        return value
    except (OSError, ValueError):
        return "0.0.0"


def record_version(version: str, path: Path = HOST_VERSION) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(version + "\n")
    temporary.chmod(0o644)
    os.replace(temporary, path)
    sync_directory(path.parent)


def offered_version(archive: Path) -> str:
    try:
        with zipfile.ZipFile(archive) as release:
            manifest = json.loads(release.read(releases.MANIFEST))
        version = manifest.get("version")
        versions.key(version)
        return str(version)
    except (OSError, KeyError, ValueError, TypeError, zipfile.BadZipFile):
        return ""


def missing(role: str, prefix: Path = Path("/")) -> bool:
    return any(
        not (prefix / target.lstrip("/")).is_file() for target, _ in TARGETS[role].values()
    )


def due(
    archive: Path, version_file: Path = HOST_VERSION, prefix: Path = Path("/"),
) -> bool:
    offered = offered_version(archive)
    if not offered:
        return False
    new, installed = versions.key(offered), versions.key(installed_version(version_file))
    return new > installed or (new == installed and missing("hub", prefix))


def _install_file(source: Path, target: Path, mode: int) -> bool:
    data = source.read_bytes()
    try:
        if target.read_bytes() == data and (target.stat().st_mode & 0o777) == mode:
            return False
    except OSError:
        pass
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{target.name}.echotrace-new")
    temporary.write_bytes(data)
    os.chown(temporary, 0, 0)
    temporary.chmod(mode)
    with temporary.open("rb") as handle:
        os.fsync(handle.fileno())
    os.replace(temporary, target)
    sync_directory(target.parent)
    return True


def install(host: Path, role: str, prefix: Path = Path("/")) -> list[str]:
    for name in TARGETS[role]:
        source = host / name
        if not source.is_file() or source.is_symlink():
            raise archives.ArchiveError("The release is missing a setup file.")
    return [
        name for name, (target, mode) in TARGETS[role].items()
        if _install_file(host / name, prefix / target.lstrip("/"), mode)
    ]


def refresh_runtime(package: Path, role: str, version: str, runtime: Path = HOST_RUNTIME) -> None:
    fresh = runtime.with_name(runtime.name + ".new")
    old = runtime.with_name(runtime.name + ".old")
    shutil.rmtree(fresh, ignore_errors=True)
    shutil.rmtree(old, ignore_errors=True)
    offline_runtime.prepare(package, fresh, role, version)
    if runtime.exists():
        os.replace(runtime, old)
    os.replace(fresh, runtime)
    sync_directory(runtime.parent)
    shutil.rmtree(old, ignore_errors=True)


def finish(
    package: Path, role: str, version: str, *, version_file: Path = HOST_VERSION,
    runtime: Path = HOST_RUNTIME, prefix: Path = Path("/"), run: Systemctl = systemctl,
    refresh: Callable[[Path, str, str, Path], None] = refresh_runtime,
    accounts: Callable[[str], None] = unlock_accounts,
) -> None:
    changed = install(package / role / "host", role, prefix)
    refresh(package / role, role, version, runtime)
    accounts(role)
    record_version(version, version_file)
    run(["daemon-reload"])
    for unit in ENABLED[role]:
        run(["enable", "--now", unit])
    if JOURNAL_FILE in changed:
        run(["--no-block", "restart", *JOURNAL_SERVICES])
    restarts = sorted({RESTARTS[role][name] for name in changed if name in RESTARTS[role]})
    for unit in [*(unit for unit in restarts if unit not in ALWAYS[role]), *ALWAYS[role]]:
        run(["--no-block", "restart", unit])


def apply(
    archive: Path, role: str, *, version_file: Path = HOST_VERSION,
    runtime: Path = HOST_RUNTIME, prefix: Path = Path("/"),
    run: Systemctl = systemctl, verify: Callable[..., str] = releases.verify,
    refresh: Callable[[Path, str, str, Path], None] = refresh_runtime,
    accounts: Callable[[str], None] = unlock_accounts,
) -> str:
    with TemporaryDirectory(prefix="echotrace-host-") as work, archive.open("rb") as source:
        package = Path(work) / "package"
        repairing = offered_version(archive) == installed_version(version_file)
        version = verify(
            source, package, current="0.0.0" if repairing else installed_version(version_file),
        )
        finish(package, role, version, version_file=version_file, runtime=runtime,
               prefix=prefix, run=run, refresh=refresh, accounts=accounts)
    return version


def apply_current_hub(root: Path = STATE_ROOT) -> str | None:
    store = Generations(root)
    archive = store.path(store.selected()) / "release.zip"
    if not archive.is_file() or not due(archive):
        return None
    return apply(archive, "hub")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if sys.argv[1:] != ["hub"]:
        raise SystemExit("Use: host_files hub")
    try:
        version = apply_current_hub()
    except (OSError, ValueError, subprocess.SubprocessError):
        LOG.exception("The update’s setup files could not be installed.")
        raise SystemExit(1) from None
    if version:
        LOG.info("Installed the setup files from version %s.", version)


if __name__ == "__main__":
    main()
