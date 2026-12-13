import sqlite3
import subprocess
import sys
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest

from hub.db.store import MIGRATIONS, connect, migrate
from hub.services.assets import write_asset
from hub.services.exhibit import Exhibit
from hub.services.generation import Generations, durable_text, prepare_restore, stage_data
from hub.services.time import Moment


class Interrupted(BaseException):
    pass


def test_interrupted_trial_recovers_old_database_and_assets(tmp_path: Path) -> None:
    generations = Generations(tmp_path)
    old, new = str(uuid4()), str(uuid4())
    root = generations.directory / old
    root.mkdir()
    original = connect(root / "hub.db")
    migrate(original)
    original.execute("INSERT INTO story(id,name) VALUES ('first','Original story')")
    asset, _ = write_asset(root / "assets", BytesIO(b"approved fixture"), 1024)
    original.close()
    durable_text(generations.pointer, old + "\n")

    def prepare(source: Path, target: Path) -> None:
        with pytest.raises(BlockingIOError), generations.maintenance(shared=True):
            raise AssertionError("Writes resumed before snapshot")
        stage_data(source, target, [asset])
        candidate = connect(target / "hub.db")
        candidate.execute("UPDATE story SET name='Trial story'")
        candidate.close()

    def fail(path: Path) -> None:
        assert path == generations.path(generations.selected())
        raise Interrupted

    def validate(path: Path) -> None:
        assert (path / "assets" / asset).read_bytes() == b"approved fixture"

    with pytest.raises(Interrupted):
        generations.activate(new, prepare, validate, fail)
    assert generations.selected() == new
    assert generations.recover() == old
    restored = connect(generations.path(generations.selected()) / "hub.db", readonly=True)
    assert restored.execute("SELECT name FROM story").fetchone()[0] == "Original story"
    restored.close()
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            "import sqlite3, sys; db = sqlite3.connect(sys.argv[1]); "
            "assert db.execute('PRAGMA user_version').fetchone() == (int(sys.argv[2]),); "
            "assert db.execute('SELECT name FROM story').fetchone() == ('Original story',)",
            str(root / "hub.db"),
            str(len(MIGRATIONS)),
        ],
        check=True,
    )


def test_restore_counts_unfinished_visit_without_inventing_duration(
    gallery: sqlite3.Connection,
    ids: dict[str, str],
) -> None:
    then = Moment(1_780_000_000_000, 10, "prior-boot", True)
    Exhibit(gallery).open("open", then)
    Exhibit(gallery).check_out("take", ids["token_a"], ids["fr"], then)
    recovery_id = str(uuid4())
    prepare_restore(gallery, recovery_id, Moment(1_781_000_000_000, 20, "restore-boot", True))
    assert gallery.execute("SELECT is_open,recovery_id FROM installation").fetchone()[:] == (
        0,
        recovery_id,
    )
    assert gallery.execute("SELECT result,duration_ms,observed_end_ms FROM journey").fetchone()[
        :
    ] == (
        "did_not_finish",
        None,
        None,
    )
    assert gallery.execute("SELECT started,did_not_finish FROM daily_total").fetchone()[:] == (1, 1)
    assert gallery.execute("SELECT state,reconcile FROM token WHERE number='07'").fetchone()[:] == (
        "out",
        1,
    )
    assert not gallery.execute("SELECT * FROM active_visit").fetchone()
