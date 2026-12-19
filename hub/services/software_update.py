import os
import shutil
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import IO

from hub import __version__
from hub.db.store import connect, mutation
from hub.services import offline_runtime, releases
from hub.services.activity import log_activity
from hub.services.assets import sync_directory
from hub.services.generation import Generations, stage_data
from hub.services.time import Moment
from hub.services.visits import installation

ARCHIVE = "release.zip"


def inspect(source: IO[bytes], destination: Path) -> str:
    version = releases.verify(source, destination, current=__version__)
    offline_runtime.preflight(destination / "hub", "hub", version)
    return version


def apply(
    root: Path, source: Path, operation: str, expected: str, now: Moment, actor: str | None,
    restart_web: Callable[[], bool],
) -> None:
    store = Generations(root)

    def prepare(old: Path, candidate: Path) -> None:
        with closing(connect(old / "hub.db", readonly=True)) as previous:
            if installation(previous)["is_open"]:
                raise ValueError("Close the exhibit before updating the hub.")
            digests = [row[0] for row in previous.execute("SELECT digest FROM asset")]
        stage_data(old, candidate, digests, plan=None)
        with source.open("rb") as archive:
            version = inspect(archive, candidate / "package")
        if version != expected:
            raise ValueError("The update file changed before confirmation.")
        python = offline_runtime.prepare(candidate / "package/hub", candidate / "runtime",
                                         "hub", expected)
        offline_runtime.run_candidate(python, "hub", expected, candidate, "prepare")
        with closing(connect(candidate / "hub.db")) as staged, mutation(staged):
            staged.execute("UPDATE node SET expected_release=? WHERE revoked=0", (expected,))
            staged.execute("DELETE FROM staff_session")
            log_activity(staged, now.wall_ms, "software_updated",
                         {"version": expected, "operation": operation}, actor)
        with closing(connect(candidate / "hub.db")) as staged:
            staged.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        shutil.rmtree(candidate / "package")
        retained = candidate / ARCHIVE
        shutil.copyfile(source, retained)
        with retained.open("rb") as handle:
            os.fsync(handle.fileno())
        candidate.chmod(0o2770)
        (candidate / "hub.db").chmod(0o660)
        (candidate / "assets").chmod(0o2770)
        for item in (candidate / "assets").iterdir():
            item.chmod(0o640)
        sync_directory(candidate)

    def check(candidate: Path) -> None:
        offline_runtime.run_candidate(
            candidate / "runtime/bin/python", "hub", expected, candidate, "check",
        )

    restarting = False

    def trial(candidate: Path) -> None:
        nonlocal restarting
        check(candidate)
        restarting = True
        if not restart_web():
            raise ValueError("The dashboard did not start on the candidate release.")

    try:
        store.activate(operation, prepare, check, trial)
    except (OSError, ValueError):
        if restarting:
            restart_web()
        raise


def failed(
    root: Path, now: Moment, operation: str, actor: str | None, version: str | None = None,
) -> None:
    store = Generations(root)
    with closing(connect(store.path(store.selected()) / "hub.db")) as db, mutation(db):
        present = db.execute(
            "SELECT 1 FROM activity_log WHERE kind='software_update_failed'"
            " AND json_extract(details,'$.operation')=?", (operation,),
        ).fetchone()
        if present is None:
            log_activity(db, now.wall_ms, "software_update_failed",
                         {"version": version or __version__, "operation": operation}, actor)
