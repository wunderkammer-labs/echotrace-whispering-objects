import sqlite3
from pathlib import Path

import pytest

from hub.db.store import MIGRATIONS, Migration, connect, migrate


def test_fresh_database_and_forward_migration(tmp_path: Path) -> None:
    path = tmp_path / "hub.db"
    db = connect(path)
    migrate(db)
    assert db.execute("SELECT is_open,story_id FROM installation").fetchone()[:] == (0, None)
    db.execute("INSERT INTO story(id,name) VALUES ('s1','Gallery')")
    second = Migration(len(MIGRATIONS) + 1, "ALTER TABLE story ADD COLUMN subtitle TEXT;")
    migrate(db, (*MIGRATIONS, second))
    assert db.execute("SELECT name,subtitle FROM story").fetchone()[:] == ("Gallery", None)
    assert db.execute("PRAGMA user_version").fetchone()[0] == len(MIGRATIONS) + 1
    with pytest.raises(ValueError, match="newer"):
        migrate(db)
    reader = connect(path, readonly=True)
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        reader.execute("DELETE FROM story")


def test_failed_migration_and_ledger_tampering(tmp_path: Path) -> None:
    db = connect(tmp_path / "hub.db")
    migrate(db)
    bad = Migration(len(MIGRATIONS) + 1, "CREATE TABLE partial (id INTEGER);\nINVALID;")
    with pytest.raises(sqlite3.OperationalError):
        migrate(db, (*MIGRATIONS, bad))
    assert db.execute("PRAGMA user_version").fetchone()[0] == len(MIGRATIONS)
    assert not db.execute("SELECT 1 FROM sqlite_schema WHERE name='partial'").fetchone()
    db.execute("UPDATE schema_migration SET sha256='altered'")
    with pytest.raises(ValueError, match="ledger"):
        migrate(db)


def test_cannot_open_unknown_existing_schema(tmp_path: Path) -> None:
    db = connect(tmp_path / "hub.db")
    db.execute("CREATE TABLE unrelated (id INTEGER)")
    with pytest.raises(ValueError, match="unrecognised"):
        migrate(db)
