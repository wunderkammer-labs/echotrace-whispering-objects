import json
from collections.abc import Callable
from dataclasses import asdict
from typing import Protocol
from uuid import uuid4

from nodes.record_store import WAITING_LIMIT, RecordStore, Stored
from shared.incidents import Record, Recorder

FLUSH_MS = 2_000
RESEND_MS = 2_000
RESEND_MAX_MS = 60_000
BATCH_RECORDS = 50
BATCH_BYTES = 32 * 1024


class Evidence(Protocol):
    def next(self) -> dict[str, object] | None: ...

    def delivered(self) -> None: ...


class Forwarder:
    def __init__(
        self,
        store: RecordStore,
        log: Recorder,
        send: Callable[[dict[str, object]], None],
    ) -> None:
        self.store = store
        self.log = log
        self.send = send
        self.unsaved: list[Record] = []
        self.batch_id = ""
        self.batch: list[Stored] = []
        self.evidence: Evidence | None = None
        self.parcel: dict[str, object] | None = None
        self.next_flush_ms = 0
        self.next_send_ms = 0
        self.backoff_ms = RESEND_MS

    def started(self) -> None:
        self.store.begin_session()

    def stopped(self) -> None:
        self.flush(everything=True)
        self.store.end_session()
        self.store.close()

    def flush(self, everything: bool = False) -> None:
        records = [*self.unsaved, *self.log.take(everything)]
        if self.store.add(records):
            self.unsaved = []
            self.store.prune()
            return
        self.unsaved = records[-WAITING_LIMIT:]
        if lost := len(records) - len(self.unsaved):
            self.log.record("diagnostics", "records_lost", "lost", reason="no_store", count=lost)

    def tick(self, now_ms: int, ready: bool) -> None:
        if now_ms >= self.next_flush_ms:
            self.next_flush_ms = now_ms + FLUSH_MS
            self.flush()
        if not ready or now_ms < self.next_send_ms:
            return
        if not self.batch and self.parcel is None:
            self._choose(now_ms)
        if not self.batch and self.parcel is None:
            return
        self.next_send_ms = now_ms + self.backoff_ms
        self.backoff_ms = min(RESEND_MAX_MS, self.backoff_ms * 2)
        try:
            self.send({"batch": self.batch_id, **(self.parcel or {
                "records": [self._row(row, now_ms) for row in self.batch],
            })})
        except (ConnectionError, ValueError) as error:
            self.log.record("diagnostics", "send_failed", "failed", error=error, repeats=True)

    def acknowledged(self, body: dict[str, object]) -> None:
        sending = bool(self.batch) or self.parcel is not None
        if not sending or body.get("batch") != self.batch_id:
            return
        status = body.get("status")
        if status not in ("stored", "rejected"):
            return
        self.next_send_ms = 0
        self.backoff_ms = RESEND_MS
        if self.parcel is not None:
            self._parcel_answered(status == "rejected", str(body.get("reason", "")))
            return
        if status == "rejected":
            self.log.record(
                "diagnostics", "records_lost", "lost", reason="hub_rejected",
                count=sum(row.count for row in self.batch), detail=str(body.get("reason", "")),
            )
        if self.batch[0].id < 0:
            self.unsaved = self.unsaved[len(self.batch):]
        else:
            self.store.remove(row.id for row in self.batch)
        self.batch = []

    def _parcel_answered(self, rejected: bool, reason: str) -> None:
        assert self.parcel is not None and self.evidence is not None
        if rejected:
            kind, rows = next(iter(self.parcel.items()))
            self.log.record(
                "diagnostics", "evidence_lost", "lost", reason="hub_rejected", detail=reason,
                kind=kind, count=len(rows) if isinstance(rows, list) else 1,
            )
        self.parcel = None
        self.evidence.delivered()

    def _choose(self, now_ms: int) -> None:
        waiting = self.store.oldest(BATCH_RECORDS)
        if not waiting:
            waiting = [
                Stored(-1 - at, self.log.host_boot, record.mono_ms, asdict(record))
                for at, record in enumerate(self.unsaved[:BATCH_RECORDS])
            ]
        chosen: list[Stored] = []
        size = 0
        for row in waiting:
            size += len(json.dumps(self._row(row, now_ms), separators=(",", ":"), default=str))
            if chosen and size > BATCH_BYTES:
                break
            chosen.append(row)
        self.batch = chosen
        if not chosen and self.evidence is not None:
            self.parcel = self.evidence.next()
        self.batch_id = str(uuid4())
        self.backoff_ms = RESEND_MS

    def _row(self, row: Stored, now_ms: int) -> dict[str, object]:
        same_boot = row.host_boot == self.log.host_boot
        shown = {key: value for key, value in row.data.items() if key != "mono_ms"}
        return {**shown, "age_ms": max(0, now_ms - row.mono_ms) if same_boot else None}
