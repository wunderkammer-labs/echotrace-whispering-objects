import json
import sqlite3
from pathlib import Path
from uuid import UUID, uuid4

from hub.db.store import mutation
from hub.services.activity import log_activity
from hub.services.assets import sync_directory
from hub.services.clock_state import mark_confirmed, os_boot_id
from hub.services.generation import durable_text
from shared.incidents import record

AUDIT_QUEUE = Path("/var/lib/echotrace/audit-queue")
QUEUE_LIMIT = 32
RECORD_BYTES = 4096
KINDS = frozenset({"clock_recovered", "certificates_repaired"})


def queued(directory: Path) -> list[Path]:
    return sorted(directory.glob("*.json"))


def queue_audit(
    directory: Path,
    wall_ms: int,
    kind: str,
    details: dict[str, object],
    os_boot: str | None = None,
) -> str:
    if kind not in KINDS:
        raise ValueError("Unknown recovery audit record")
    if len(queued(directory)) >= QUEUE_LIMIT:
        raise ValueError("The recovery audit queue is full")
    record = str(uuid4())
    text = json.dumps(
        {
            "id": record,
            "occurred_ms": wall_ms,
            "kind": kind,
            "details": details,
            "os_boot": os_boot or os_boot_id(),
        },
        allow_nan=False,
        sort_keys=True,
    )
    if len(text) > RECORD_BYTES:
        raise ValueError("Recovery audit record is too large")
    durable_text(directory / f"{record}.json", text)
    return record


def parse(path: Path) -> tuple[str, int, str, dict[str, object], object]:
    if path.stat().st_size > RECORD_BYTES:
        raise ValueError("Recovery audit record is too large")
    record = json.loads(path.read_text(encoding="utf-8"))
    identity = str(UUID(record["id"]))
    if path.name != f"{identity}.json" or record["kind"] not in KINDS:
        raise ValueError("Unexpected recovery audit record")
    occurred, details = record["occurred_ms"], record["details"]
    if not isinstance(occurred, int) or isinstance(occurred, bool) or not isinstance(details, dict):
        raise ValueError("Unexpected recovery audit record")
    return identity, occurred, record["kind"], details, record.get("os_boot")


def clock_recovered_this_boot(directory: Path, os_boot: str | None = None) -> bool:
    current = os_boot or os_boot_id()
    for path in queued(directory):
        try:
            _, _, kind, _, recorded_boot = parse(path)
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if kind == "clock_recovered" and current is not None and recorded_boot == current:
            return True
    return False


def import_audit(
    db: sqlite3.Connection, directory: Path, wall_ms: int, os_boot: str | None = None
) -> int:
    current = os_boot or os_boot_id()
    imported = 0
    for path in queued(directory):
        try:
            identity, occurred, kind, details, recorded_boot = parse(path)
        except (OSError, ValueError, KeyError, TypeError) as error:
            record(
                "service", "audit_unreadable", "failed", error=error, repeats=True,
                file=path.name,
            )
            continue
        with mutation(db):
            fresh = db.execute(
                "INSERT INTO audit_import(id) VALUES (?) ON CONFLICT DO NOTHING", (identity,)
            ).rowcount
            if fresh:
                log_activity(db, occurred, kind, details)
                imported += 1
                if kind == "clock_recovered" and current is not None and recorded_boot == current:
                    mark_confirmed(db, wall_ms, current)
        path.unlink()
    if imported:
        sync_directory(directory)
    return imported
