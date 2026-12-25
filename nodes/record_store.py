import json
import os
import sqlite3
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path

from shared.incidents import Record, Recorder

LIMIT_BYTES = 2 * 1024 * 1024
AGE_MS = 24 * 60 * 60 * 1000
CLOCK_SET_MS = 1_767_225_600_000
WAITING_LIMIT = 2_000
FAILURES = (sqlite3.Error, OSError)
SCHEMA = (
    "CREATE TABLE IF NOT EXISTS record (id INTEGER PRIMARY KEY AUTOINCREMENT,"
    " host_boot TEXT NOT NULL, mono_ms INTEGER NOT NULL, wall_ms INTEGER NOT NULL,"
    " size INTEGER NOT NULL, count INTEGER NOT NULL, data TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS session (id INTEGER PRIMARY KEY CHECK (id=1),"
    " boot TEXT NOT NULL, wall_ms INTEGER NOT NULL, stopped INTEGER NOT NULL)",
)


@dataclass(frozen=True)
class Stored:
    id: int
    host_boot: str
    mono_ms: int
    data: dict[str, object]

    @property
    def event(self) -> str:
        return str(self.data["event"])

    @property
    def reason(self) -> str:
        return str(self.data["reason"])

    @property
    def outcome(self) -> str:
        return str(self.data["outcome"])

    @property
    def context(self) -> dict[str, object]:
        value = self.data["context"]
        assert isinstance(value, dict)
        return value

    @property
    def count(self) -> int:
        value = self.data["count"]
        assert isinstance(value, int)
        return value


class RecordStore:
    def __init__(self, path: Path, log: Recorder, limit_bytes: int = LIMIT_BYTES) -> None:
        self.path = path
        self.log = log
        self.limit_bytes = limit_bytes
        self.db: sqlite3.Connection | None = None
        try:
            self.db = self._open()
        except sqlite3.DatabaseError as error:
            self._replace(error)
        except OSError as error:
            self._failed(error)

    def _open(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, isolation_level=None, timeout=1)
        try:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=NORMAL")
            for statement in SCHEMA:
                db.execute(statement)
        except BaseException:
            db.close()
            raise
        return db

    def _replace(self, error: sqlite3.DatabaseError) -> None:
        try:
            os.replace(self.path, self.path.with_name(self.path.name + ".damaged"))
            self.db = self._open()
        except FAILURES as failure:
            self._failed(failure)
            return
        self.log.record("diagnostics", "store_replaced", "lost", error=error)

    def _failed(self, error: BaseException) -> None:
        self.log.record("diagnostics", "store_failed", "failed", error=error, repeats=True)

    def add(self, records: Iterable[Record]) -> bool:
        rows = []
        for record in records:
            data = json.dumps(asdict(record), separators=(",", ":"), default=str)
            rows.append((
                self.log.host_boot, record.mono_ms, record.wall_ms, len(data), record.count, data,
            ))
        if not rows:
            return True
        if self.db is None:
            return False
        try:
            with self.db:
                self.db.execute("BEGIN")
                self.db.executemany(
                    "INSERT INTO record(host_boot,mono_ms,wall_ms,size,count,data)"
                    " VALUES (?,?,?,?,?,?)", rows,
                )
        except FAILURES as error:
            self._failed(error)
            return False
        return True

    def prune(self) -> None:
        if self.db is None:
            return
        wall, mono = self.log.wall(), self.log.mono()
        try:
            self._discard(
                "SELECT id FROM record WHERE (host_boot=? AND mono_ms<?)"
                " OR (host_boot!=? AND wall_ms>=? AND wall_ms<?)",
                (self.log.host_boot, mono - AGE_MS, self.log.host_boot, CLOCK_SET_MS,
                 wall - AGE_MS), "too_old",
            )
            if self.size() > self.limit_bytes:
                self._discard(
                    "SELECT id FROM (SELECT id, sum(size) OVER (ORDER BY id DESC) AS kept"
                    " FROM record) WHERE kept>?", (self.limit_bytes * 9 // 10,), "store_full",
                )
        except FAILURES as error:
            self._failed(error)

    def _discard(self, chosen: str, values: tuple[object, ...], reason: str) -> None:
        assert self.db is not None
        with self.db:
            self.db.execute("BEGIN")
            count, first, last = self.db.execute(
                f"SELECT coalesce(sum(count),0),min(wall_ms),max(wall_ms) FROM record"
                f" WHERE id IN ({chosen})", values,
            ).fetchone()
            if count:
                self.db.execute(f"DELETE FROM record WHERE id IN ({chosen})", values)
        if count:
            self.log.record(
                "diagnostics", "records_lost", "lost", reason=reason, count=count,
                first_wall_ms=first, last_wall_ms=last,
            )

    def oldest(self, limit: int) -> list[Stored]:
        if self.db is None:
            return []
        try:
            rows = self.db.execute(
                "SELECT id,host_boot,mono_ms,data FROM record ORDER BY id LIMIT ?", (limit,)
            ).fetchall()
        except FAILURES as error:
            self._failed(error)
            return []
        return [Stored(row[0], row[1], row[2], json.loads(row[3])) for row in rows]

    def remove(self, ids: Iterable[int]) -> None:
        if self.db is None:
            return
        try:
            with self.db:
                self.db.execute("BEGIN")
                self.db.executemany("DELETE FROM record WHERE id=?", [(key,) for key in ids])
        except FAILURES as error:
            self._failed(error)

    def waiting(self) -> int:
        return self._number("SELECT count(*) FROM record")

    def size(self) -> int:
        return self._number("SELECT coalesce(sum(size),0) FROM record")

    def _number(self, query: str) -> int:
        if self.db is None:
            return 0
        try:
            return int(self.db.execute(query).fetchone()[0])
        except FAILURES as error:
            self._failed(error)
            return 0

    def begin_session(self) -> None:
        if self.db is None:
            return
        try:
            previous = self.db.execute("SELECT boot,wall_ms,stopped FROM session").fetchone()
            self.db.execute(
                "INSERT INTO session VALUES (1,?,?,0) ON CONFLICT(id) DO UPDATE SET"
                " boot=excluded.boot,wall_ms=excluded.wall_ms,stopped=0",
                (self.log.boot, self.log.wall()),
            )
        except FAILURES as error:
            self._failed(error)
            return
        if previous is not None and not previous[2]:
            self.log.record(
                "service", "unexpected_stop", "unknown", boot=previous[0],
                started_wall_ms=previous[1],
            )

    def end_session(self) -> None:
        if self.db is None:
            return
        try:
            self.db.execute("UPDATE session SET stopped=1")
        except FAILURES as error:
            self._failed(error)

    def close(self) -> None:
        if self.db is not None:
            self.db.close()
            self.db = None
