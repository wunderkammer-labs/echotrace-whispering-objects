import fcntl
import json
import os
import shutil
import sqlite3
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import UUID

from hub.db.store import MIGRATIONS, Migration, connect, migrate, mutation
from hub.services.assets import asset_path, sha256_file, sync_directory
from hub.services.time import Moment
from hub.services.visits import classify_visit


def durable_text(path: Path, text: str) -> None:
    write_text(path, text, mode=0o640)


def write_text(path: Path, text: str, *, mode: int) -> None:
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as handle:
        temporary = Path(handle.name)
        try:
            os.fchmod(handle.fileno(), mode)
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
            os.replace(temporary, path)
            sync_directory(path.parent)
        finally:
            temporary.unlink(missing_ok=True)


class Generations:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.directory = root / "generations"
        self.directory.mkdir(parents=True, exist_ok=True)
        self.pointer = root / "current"
        self.journal = root / "activation.json"

    def path(self, generation: str) -> Path:
        if str(UUID(generation)) != generation:
            raise ValueError("Invalid generation identity")
        path = self.directory / generation
        if path.is_symlink() or not path.is_dir():
            raise ValueError("Generation is unavailable")
        return path

    @contextmanager
    def maintenance(self, *, shared: bool = False) -> Iterator[None]:
        path = self.root / "maintenance.lock"
        descriptor = os.open(path, os.O_RDONLY | os.O_CREAT, 0o640)
        try:
            fcntl.flock(descriptor, (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | fcntl.LOCK_NB)
            yield
        finally:
            os.close(descriptor)

    def selected(self) -> str:
        current = self.pointer.read_text().strip()
        self.path(current)
        return current

    def recover(self) -> str:
        if not self.journal.exists():
            return self.selected()
        record = json.loads(self.journal.read_text())
        if record["state"] not in {"prepared", "accepted"}:
            raise ValueError("Activation record is unreadable")
        accepted = record["state"] == "accepted"
        choice = str(record["candidate" if accepted else "old"])
        self.path(choice)
        durable_text(self.pointer, choice + "\n")
        self.journal.unlink()
        sync_directory(self.root)
        if not accepted:
            self.discard(str(record["candidate"]))
        return choice

    def discard(self, candidate: str) -> None:
        if str(UUID(candidate)) != candidate or candidate == self.selected():
            raise ValueError("Only an unselected candidate can be discarded")
        path = self.directory / candidate
        if path.is_symlink():
            raise ValueError("Generation is unavailable")
        shutil.rmtree(path, ignore_errors=True)
        sync_directory(self.directory)

    def activate(
        self,
        new: str,
        prepare: Callable[[Path, Path], None],
        validate: Callable[[Path], None],
        trial: Callable[[Path], None],
    ) -> None:
        with self.maintenance():
            old = self.recover()
            if new == old:
                raise ValueError("Select a separate candidate generation")
            if str(UUID(new)) != new:
                raise ValueError("Invalid candidate generation identity")
            if (self.directory / new).exists():
                raise ValueError("Select a fresh candidate generation")
            try:
                prepare(self.path(old), self.directory / new)
                path = self.path(new)
                validate(path)
            except BaseException:
                self.discard(new)
                raise
            record = {"state": "prepared", "old": old, "candidate": new}
            durable_text(self.journal, json.dumps(record))
            try:
                durable_text(self.pointer, new + "\n")
                trial(path)
            except Exception:
                self.recover()
                raise
            record["state"] = "accepted"
            durable_text(self.journal, json.dumps(record))
            self.recover()


def stage_data(
    source: Path,
    staged: Path,
    required_digests: list[str],
    plan: Sequence[Migration] | None = MIGRATIONS,
) -> None:
    staged.mkdir()
    estimate = (source / "hub.db").stat().st_size
    assets = [asset_path(source / "assets", digest) for digest in required_digests]
    free = shutil.disk_usage(staged).free
    if free < 2 * estimate + sum(path.stat().st_size for path in assets):
        raise ValueError("Insufficient space to prepare the candidate")
    destination = staged / "assets"
    destination.mkdir()
    for asset in assets:
        if sha256_file(asset) != asset.name:
            raise ValueError("Source asset hash mismatch")
        copy = destination / asset.name
        shutil.copyfile(asset, copy)
        if sha256_file(copy) != asset.name:
            raise ValueError("Staged asset hash mismatch")
        with copy.open("rb") as handle:
            os.fsync(handle.fileno())
    sync_directory(destination)
    original = connect(source / "hub.db", readonly=True)
    snapshot = connect(staged / "hub.db")
    try:
        original.backup(snapshot)
        if plan is not None:
            migrate(snapshot, plan)
        snapshot.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        original.close()
        snapshot.close()
    with (staged / "hub.db").open("rb") as handle:
        os.fsync(handle.fileno())
    sync_directory(staged)


DEVICE_ISSUE_KINDS = (
    "not_responding", "hub_unreachable", "old_settings", "old_release", "unassigned",
    "token_unseen", "battery_low", "certificate_expiring", "clock_unconfirmed",
)


def settle_device_issues(db: sqlite3.Connection, now: Moment) -> None:
    marks = ",".join("?" * len(DEVICE_ISSUE_KINDS))
    facts = [row[0] for row in db.execute(
        f"SELECT a.fact_id FROM active_issue a JOIN issue_fact f ON f.id=a.fact_id"
        f" WHERE f.kind IN ({marks})",
        DEVICE_ISSUE_KINDS,
    )]
    db.executemany(
        "UPDATE issue_fact SET resolved_ms=? WHERE id=?", [(now.wall_ms, f) for f in facts],
    )
    db.executemany("DELETE FROM active_issue WHERE fact_id=?", [(f,) for f in facts])


def prepare_restore(db: sqlite3.Connection, recovery_id: str, now: Moment) -> None:
    with mutation(db):
        for row in db.execute("SELECT * FROM journey WHERE result='in_progress'").fetchall():
            classify_visit(db, row, "did_not_finish", "restore", now)
        db.execute(
            "UPDATE placement_fact SET removed_ms=? WHERE removed_ms IS NULL", (now.wall_ms,)
        )
        db.execute("DELETE FROM active_visit")
        db.execute("DELETE FROM node_state")
        db.execute("DELETE FROM object_check")
        settle_device_issues(db, now)
        db.execute("DELETE FROM staff_session")
        db.execute("DELETE FROM staff_operation")
        db.execute("DELETE FROM ingest_receipt")
        db.execute("DELETE FROM publish_outbox")
        db.execute("UPDATE token SET generation=generation+1,reconcile=(state='out')")
        db.execute("UPDATE exhibit_session SET close_reason='restore' WHERE close_reason IS NULL")
        db.execute(
            "UPDATE installation SET is_open=0,recovery_id=?,gate_rev=gate_rev+1,"
            "eligibility_epoch=eligibility_epoch+1 WHERE id=1",
            (str(UUID(recovery_id)),),
        )
