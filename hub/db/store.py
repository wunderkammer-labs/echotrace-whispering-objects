import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from hub.db.catalogue import CATALOGUE
from hub.db.installation import INSTALLATION, TOKEN_MIGRATION
from hub.db.pairing import PAIRING
from hub.db.reporting import REPORTING


@dataclass(frozen=True)
class Migration:
    version: int
    sql: str

    @property
    def digest(self) -> str:
        return sha256(self.sql.encode()).hexdigest()


MIGRATIONS = (
    Migration(1, CATALOGUE + INSTALLATION + REPORTING),
    Migration(2, TOKEN_MIGRATION),
    Migration(3, PAIRING),
)
WAL_LIMIT_BYTES = 4 * 1024 * 1024


@contextmanager
def mutation(db: sqlite3.Connection) -> Iterator[None]:
    started = not db.in_transaction
    db.execute("BEGIN IMMEDIATE" if started else "SAVEPOINT mutation")
    try:
        yield
    except BaseException:
        if started:
            db.rollback()
        else:
            db.execute("ROLLBACK TO mutation")
            db.execute("RELEASE mutation")
        raise
    if started:
        db.commit()
    else:
        db.execute("RELEASE mutation")


def connect(path: Path, readonly: bool = False) -> sqlite3.Connection:
    location = path.resolve().as_uri() + ("?mode=ro" if readonly else "?mode=rwc")
    db = sqlite3.connect(location, uri=True, isolation_level=None, timeout=2)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    if readonly:
        db.execute("PRAGMA query_only = ON")
    else:
        db.execute("PRAGMA journal_mode = WAL")
        db.execute("PRAGMA synchronous = FULL")
        db.execute("PRAGMA wal_autocheckpoint = 0")
        db.execute(f"PRAGMA journal_size_limit = {WAL_LIMIT_BYTES}")
    return db


def statements(sql: str) -> Iterator[str]:
    tail = ""
    for line in sql.splitlines(keepends=True):
        tail += line
        if sqlite3.complete_statement(tail):
            yield tail
            tail = ""
    if tail.strip():
        raise ValueError("Incomplete migration statement")


def migrate(db: sqlite3.Connection, plan: Sequence[Migration] = MIGRATIONS) -> None:
    if [migration.version for migration in plan] != list(range(1, len(plan) + 1)):
        raise ValueError("Migration versions must be consecutive")
    with mutation(db):
        version = int(db.execute("PRAGMA user_version").fetchone()[0])
        if version > len(plan):
            raise ValueError("Database schema is newer than this release")
        if version == 0:
            if db.execute("SELECT name FROM sqlite_schema WHERE type='table'").fetchone():
                raise ValueError("Cannot initialise an unrecognised database")
            db.execute(
                "CREATE TABLE schema_migration "
                "(version INTEGER PRIMARY KEY, sha256 TEXT NOT NULL) STRICT"
            )
        expected = [(step.version, step.digest) for step in plan[:version]]
        recorded = [
            tuple(row)
            for row in db.execute("SELECT version,sha256 FROM schema_migration ORDER BY version")
        ]
        if recorded != expected:
            raise ValueError("Migration ledger does not match the release")
        for step in plan[version:]:
            for statement in statements(step.sql):
                db.execute(statement)
            db.execute("INSERT INTO schema_migration VALUES (?,?)", (step.version, step.digest))
            db.execute(f"PRAGMA user_version = {step.version}")
        if version == 0:
            db.execute(
                "INSERT INTO installation(id,installation_id,recovery_id) VALUES (1,?,?)",
                (str(uuid4()), str(uuid4())),
            )
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("Database relationship validation failed")


def open_current(db: sqlite3.Connection, plan: Sequence[Migration] = MIGRATIONS) -> None:
    version = int(db.execute("PRAGMA user_version").fetchone()[0])
    if version == 0:
        migrate(db, plan)
        return
    if version != plan[-1].version:
        raise ValueError("Select a compatible generation before starting the hub")
    if [
        tuple(row)
        for row in db.execute("SELECT version,sha256 FROM schema_migration ORDER BY version")
    ] != [(step.version, step.digest) for step in plan]:
        raise ValueError("Migration ledger does not match the release")
