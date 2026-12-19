import json
import logging
import shutil
import time
from contextlib import ExitStack
from pathlib import Path
from threading import Thread
from uuid import UUID, uuid4

from hub import export_job
from hub.services import backup, restore_queue
from hub.services.generation import Generations, durable_text

MAX_SECONDS = 600
MAX_JOBS = 4
LOG = logging.getLogger(__name__)


def _write(directory: Path, state: dict[str, object]) -> None:
    durable_text(directory / "status.json", json.dumps(state))


def _prepare(
    generation: Path, directory: Path, lock: ExitStack, state: dict[str, object], now_ms: int,
) -> None:
    with lock:
        try:
            root = generation.parents[1]
            store = Generations(root)
            with store.maintenance(shared=True):
                if (
                    store.journal.exists() or restore_queue.pending(root).exists()
                    or store.selected() != generation.name
                ):
                    raise ValueError("The installation changed during backup preparation.")
                backup.create(generation, directory / "backup.zip", now_ms)
            state["state"] = "ready"
        except Exception:
            LOG.exception("Backup preparation failed")
            state["state"] = "failed"
        _write(directory, state)


def start(generation: Path, session: str, filename: str, now_ms: int) -> str:
    root = generation.parents[1]
    lock = ExitStack()
    directory = None
    try:
        lock.enter_context(export_job.export_slot(root))
        home = root / ".backup-downloads"
        home.mkdir(mode=0o700, exist_ok=True)
        home.chmod(0o700)
        now = time.time()
        for old in home.iterdir():
            if old.is_dir() and now - old.stat().st_mtime > MAX_SECONDS:
                shutil.rmtree(old, ignore_errors=True)
        if sum(entry.is_dir() for entry in home.iterdir()) >= MAX_JOBS:
            raise export_job.ExportBusy("Too many recent backup downloads.")
        identifier = uuid4().hex
        directory = home / identifier
        directory.mkdir(mode=0o700)
        state = {
            "state": "preparing", "session": session, "generation": generation.name,
            "filename": filename, "started": now,
        }
        _write(directory, state)
        Thread(
            target=_prepare, args=(generation, directory, lock, state, now_ms), daemon=True,
        ).start()
    except BaseException:
        lock.close()
        if directory is not None:
            shutil.rmtree(directory, ignore_errors=True)
        raise
    return identifier


def status(generation: Path, session: str, identifier: str) -> tuple[dict[str, str], Path] | None:
    try:
        if UUID(identifier).hex != identifier:
            return None
        directory = generation.parents[1] / ".backup-downloads" / identifier
        data = json.loads((directory / "status.json").read_text())
        elapsed = time.time() - data["started"]
        if (data["generation"], data["session"]) != (generation.name, session):
            return None
        if elapsed >= MAX_SECONDS:
            return None
        return {"state": data["state"], "filename": data["filename"]}, directory / "backup.zip"
    except (FileNotFoundError, ValueError, TypeError, KeyError):
        return None
