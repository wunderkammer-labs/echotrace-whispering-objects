import errno
import shutil
import subprocess
import sys
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest

from hub.db.store import MIGRATIONS, connect, migrate, open_current
from hub.services.assets import write_asset
from hub.services.generation import Generations, durable_text, stage_data
from tests.unit.migration_plans import NEXT

REPOSITORY = Path(__file__).resolve().parents[2]
CHILD = Path(__file__).with_name("activation_child.py")
KILLED = 9


class Installed:
    def __init__(self, root: Path) -> None:
        self.generations = Generations(root)
        self.old, self.new = str(uuid4()), str(uuid4())
        home = self.generations.directory / self.old
        home.mkdir()
        db = connect(home / "hub.db")
        migrate(db)
        db.execute("INSERT INTO story(id,name) VALUES ('first','Original story')")
        db.close()
        self.asset, _ = write_asset(home / "assets", BytesIO(b"approved fixture"), 1024)
        durable_text(self.generations.pointer, self.old + "\n")

    def run_child(self, point: str) -> int:
        command = [
            sys.executable,
            "-I",
            str(CHILD),
            str(REPOSITORY),
            str(self.generations.root),
            self.old,
            self.new,
            self.asset,
            point,
        ]
        return subprocess.run(command, check=False, timeout=60).returncode

    def assert_old_release_reads_old_data(self) -> None:
        assert Generations(self.generations.root).recover() == self.old
        home = self.generations.path(self.old)
        db = connect(home / "hub.db")
        try:
            open_current(db, MIGRATIONS)
            assert db.execute("SELECT name FROM story").fetchone()[0] == "Original story"
            assert db.execute("PRAGMA user_version").fetchone()[0] == MIGRATIONS[-1].version
        finally:
            db.close()
        assert (home / "assets" / self.asset).read_bytes() == b"approved fixture"
        assert not self.generations.journal.exists()


@pytest.mark.parametrize(
    "point",
    ["before_snapshot", "during_migration", "after_pointer_switch", "before_acceptance"],
)
def test_a_killed_activation_before_acceptance_returns_to_the_old_release(
    tmp_path: Path, point: str
) -> None:
    installed = Installed(tmp_path)
    assert installed.run_child(point) == KILLED
    installed.assert_old_release_reads_old_data()


def test_a_killed_activation_after_acceptance_keeps_the_new_release(tmp_path: Path) -> None:
    installed = Installed(tmp_path)
    assert installed.run_child("after_acceptance") == KILLED
    assert Generations(tmp_path).recover() == installed.new
    db = connect(installed.generations.path(installed.new) / "hub.db")
    try:
        with pytest.raises(ValueError, match="compatible generation"):
            open_current(db, MIGRATIONS)
        open_current(db, NEXT)
        assert db.execute("SELECT name,subtitle FROM story").fetchone()[:] == (
            "Original story",
            "Trial",
        )
    finally:
        db.close()


def test_a_completed_activation_selects_the_migrated_generation(tmp_path: Path) -> None:
    installed = Installed(tmp_path)
    assert installed.run_child("none") == 0
    assert installed.generations.selected() == installed.new
    assert not installed.generations.journal.exists()


def test_running_out_of_space_while_staging_leaves_the_old_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    installed = Installed(tmp_path)

    def full(source: Path, target: Path) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(shutil, "copyfile", full)

    def prepare(source: Path, target: Path) -> None:
        stage_data(source, target, [installed.asset], NEXT)

    with pytest.raises(OSError) as caught:
        installed.generations.activate(installed.new, prepare, lambda path: None, lambda path: None)
    assert caught.value.errno == errno.ENOSPC
    assert not (installed.generations.directory / installed.new).exists()
    installed.assert_old_release_reads_old_data()


def test_too_little_free_space_is_refused_before_copying(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    installed = Installed(tmp_path)
    usage = shutil.disk_usage(tmp_path)
    monkeypatch.setattr(shutil, "disk_usage", lambda path: usage._replace(free=1))

    def prepare(source: Path, target: Path) -> None:
        stage_data(source, target, [installed.asset], NEXT)

    with pytest.raises(ValueError, match="Insufficient space"):
        installed.generations.activate(installed.new, prepare, lambda path: None, lambda path: None)
    installed.assert_old_release_reads_old_data()


def test_a_failed_trial_returns_to_the_old_release_and_discards_the_candidate(
    tmp_path: Path,
) -> None:
    installed = Installed(tmp_path)

    def prepare(source: Path, target: Path) -> None:
        stage_data(source, target, [installed.asset], NEXT)

    def unhealthy(path: Path) -> None:
        raise RuntimeError("Health check failed")

    with pytest.raises(RuntimeError):
        installed.generations.activate(installed.new, prepare, lambda path: None, unhealthy)
    assert not (installed.generations.directory / installed.new).exists()
    installed.assert_old_release_reads_old_data()
