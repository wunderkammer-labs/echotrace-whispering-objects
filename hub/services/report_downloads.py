import json
import logging
import re
import shutil
import time
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from threading import Thread
from typing import Any
from uuid import UUID, uuid4

from hub import export_job
from hub.services.assets import asset_path, sha256_file
from hub.services.generation import Generations
from hub.services.report_resources import LOGO_MAX_BYTES
from hub.services.report_view import ReportRange

MAX_AGE_SECONDS = 600
MAX_JOBS = 8
LOG = logging.getLogger(__name__)


class DownloadLimit(RuntimeError):
    pass


@dataclass(frozen=True)
class Download:
    generation: Path
    story: str
    session: str
    kind: str
    window: ReportRange
    paper: str
    logo: str | None
    observed_ms: int
    title: str


def _folder(generation: Path) -> Path:
    return generation.parents[1] / ".report-downloads"


def _state(directory: Path, data: dict[str, Any], state: str) -> None:
    temp = directory / "status.tmp"
    temp.write_text(json.dumps({**data, "state": state}), encoding="utf-8")
    temp.replace(directory / "status.json")


def _started(directory: Path) -> float:
    try:
        data = json.loads((directory / "status.json").read_text(encoding="utf-8"))
        return float(data["started"])
    except (OSError, ValueError, KeyError, TypeError):
        return directory.stat().st_mtime


def start(job: Download, saved: dict[str, Any]) -> str:
    root = job.generation.parents[1]
    lock = ExitStack()
    directory = None
    try:
        slot = lock.enter_context(export_job.export_slot(root))
        folder = _folder(job.generation)
        folder.mkdir(mode=0o700, exist_ok=True)
        now = time.time()
        for path in folder.iterdir():
            if path.is_dir() and now - _started(path) > MAX_AGE_SECONDS:
                shutil.rmtree(path, ignore_errors=True)
        if sum(1 for path in folder.iterdir() if path.is_dir()) >= MAX_JOBS:
            raise DownloadLimit("too many recent downloads")
        identifier = uuid4().hex
        directory = folder / identifier
        directory.mkdir(mode=0o700)
        suffix = "pdf" if job.kind == "pdf" else "zip"
        first, last = job.window.first, job.window.last
        slug = re.sub(r"[^a-z]+", "-", job.title.lower()).strip("-")[:80] or "exhibit"
        data = {
            "story": job.story, "session": job.session,
            "generation": job.generation.name, "kind": job.kind,
            "started": now, "filename": (
                f"echotrace-{slug}-{first.isoformat()}-to-{last.isoformat()}.{suffix}"
            ),
        }
        _state(directory, data, "preparing")
        args = (job, directory, lock, slot, data, saved)
        thread = Thread(target=_prepare, args=args, daemon=True)
        thread.start()
    except BaseException:
        lock.close()
        if directory is not None:
            shutil.rmtree(directory, ignore_errors=True)
        raise
    return identifier


def _prepare(
    job: Download, directory: Path, lock: ExitStack, slot: int,
    data: dict[str, Any], saved: dict[str, Any],
) -> None:
    state = "failed"
    with lock:
        work = directory / "work"
        try:
            generations = Generations(job.generation.parents[1])
            with generations.maintenance(shared=True):
                if generations.journal.exists() or generations.selected() != job.generation.name:
                    raise export_job.ExportFailed("the installation changed during export")
                work.mkdir()
                database = work / "hub.db"
                export_job.snapshot(job.generation / "hub.db", database)
                control = work / "selection.json"
                control.write_text(json.dumps(saved), encoding="utf-8")
                logo = None
                if job.logo and job.kind == "pdf":
                    source = asset_path(job.generation / "assets", job.logo)
                    if source.stat().st_size > LOGO_MAX_BYTES:
                        raise export_job.ExportFailed("the museum logo exceeds the export limit")
                    logo = work / "museum-logo"
                    shutil.copyfile(source, logo)
                    if sha256_file(logo) != job.logo:
                        raise export_job.ExportFailed("the museum logo failed verification")
                result = export_job.run(
                    job.kind,
                    export_job.ExportRequest(
                        db_path=database, story_id=job.story, out=work, exported_ms=job.observed_ms,
                        window_from=job.window.start_ms, window_to=job.window.end_ms,
                        page_size=job.paper, logo=logo, selection=control,
                    ),
                    slot=slot,
                )
                result.path.replace(directory / "download")
                state = "ready"
        except Exception:
            LOG.exception("Interactive report export failed")
        finally:
            shutil.rmtree(work, ignore_errors=True)
    _state(directory, data, state)


def status(
    generation: Path, story: str, session: str, identifier: str,
) -> tuple[dict[str, str], Path] | None:
    try:
        if UUID(identifier).hex != identifier:
            return None
        directory = _folder(generation) / identifier
        data = json.loads((directory / "status.json").read_text(encoding="utf-8"))
    except (ValueError, FileNotFoundError):
        return None
    if (data["session"], data["generation"], data["story"]) != (session, generation.name, story):
        return None
    elapsed = time.time() - data["started"]
    if elapsed > MAX_AGE_SECONDS:
        return None
    state = data["state"]
    if state == "preparing" and elapsed > export_job.WALL_SECONDS + export_job.SNAPSHOT_SECONDS:
        state = "failed"
    return {
        "state": state, "filename": data["filename"], "kind": data.get("kind", ""),
    }, directory / "download"
