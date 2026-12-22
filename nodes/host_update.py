import json
import logging
import os
import pwd
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

from hub.services import archives, host_files, offline_runtime, releases
from hub.services.generation import Generations, write_text
from nodes.fetch import MediaFetch
from nodes.software_update import FAILURE, PENDING, advertised, update_directory
from shared.mqtt_topics import fields, named
from shared.runtime_config import read_config

LOG = logging.getLogger(__name__)
ROOT = Path("/var/lib/echotrace")
CONFIG = Path("/etc/echotrace/node.json")
OWNER = "echotrace-node"


def own(path: Path, owner: str = OWNER) -> None:
    account = pwd.getpwnam(owner)
    for directory, folders, files in os.walk(path):
        for name in [*folders, *files]:
            os.lchown(Path(directory) / name, account.pw_uid, account.pw_gid)
    os.lchown(path, account.pw_uid, account.pw_gid)


def clear_leftovers(store: Generations, root: Path) -> None:
    if store.journal.exists():
        return
    selected = store.selected()
    for entry in store.directory.iterdir():
        try:
            identity = str(UUID(entry.name))
        except ValueError:
            continue
        if identity == entry.name and identity != selected and not entry.is_symlink():
            shutil.rmtree(entry, ignore_errors=True)
    for entry in root.glob(".object-update-*"):
        if entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(entry, ignore_errors=True)


def hub_connection(config: dict[str, object]) -> MediaFetch:
    media = fields(config["media"])
    return MediaFetch(
        named(media["base_url"]), Path(named(media["ca"])),
        Path(named(media["certificate"])), Path(named(media["key"])),
    )


def record_failure(directory: Path, version: str) -> None:
    path = directory / FAILURE
    try:
        previous = json.loads(path.read_text())
        count = int(previous["count"]) if previous.get("version") == version else 0
    except (OSError, ValueError, KeyError, TypeError):
        count = 0
    write_text(path, json.dumps({"version": version, "count": count + 1}), mode=0o640)
    own(path)


def update(root: Path = ROOT, config_path: Path = CONFIG) -> str:
    hub = hub_connection(read_config(config_path))
    store = Generations(root)
    archive = update_directory(root) / PENDING
    with store.maintenance():
        store.recover()
        clear_leftovers(store, root)
    with TemporaryDirectory(dir=root, prefix=".object-update-") as work:
        package = Path(work) / "package"
        with archive.open("rb") as source:
            version = releases.verify(source, package, current=host_files.installed_version())

        def prepare(_old: Path, candidate: Path) -> None:
            candidate.mkdir(mode=0o2770)
            offline_runtime.prepare(package / "node", candidate / "runtime", "node", version)
            own(candidate)

        def check(candidate: Path) -> None:
            offline_runtime.run_candidate(
                candidate / "runtime/bin/python", "node", version, candidate, "check",
            )
            own(candidate)

        def trial(candidate: Path) -> None:
            if advertised(hub.base_url, hub.context) != version:
                raise ValueError("The exhibit must remain closed while updating an object.")
            check(candidate)

        store.activate(str(uuid4()), prepare, check, trial)
        host_files.finish(package, "node", version)
    return version


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    directory = update_directory(ROOT)
    offered = host_files.offered_version(directory / PENDING) or "unknown"
    try:
        version = update()
    except (OSError, ValueError, archives.ArchiveError, subprocess.SubprocessError, KeyError):
        LOG.exception("The object update failed. Existing software is still available.")
        record_failure(directory, offered)
        raise SystemExit(1) from None
    finally:
        (directory / PENDING).unlink(missing_ok=True)
    (directory / FAILURE).unlink(missing_ok=True)
    LOG.info("The object is now on version %s.", version)
    host_files.systemctl(["--no-block", "restart", "echotrace-node.service"])


if __name__ == "__main__":
    main()
