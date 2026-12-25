import base64
import json
import zlib
from collections import deque
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass
from pathlib import Path
from threading import Event, Thread

from hub.services.generation import write_text
from shared import device_snapshot, journal
from shared.incidents import kernel_boot, monotonic_ms, record

JOURNAL_SECONDS = 10
SNAPSHOT_SECONDS = 30 * 60
WAITING_LIMIT = 8
READ_LINES = 200
BATCH_BYTES = 32 * 1024
PIECE_CHARACTERS = 60_000
DAY_MS = 24 * 3_600_000
Snapshot = Callable[[], list[device_snapshot.Section]]
FileList = Callable[[], device_snapshot.Section]


@dataclass(frozen=True)
class Parcel:
    kind: str
    rows: list[dict[str, object]]
    cursor: str = ""


def pieces(content: str) -> Iterator[str]:
    for start in range(0, max(1, len(content)), PIECE_CHARACTERS):
        text = content[start:start + PIECE_CHARACTERS]
        packed = base64.b64encode(zlib.compress(text.encode("utf-8", "replace"))).decode("ascii")
        if len(packed) > BATCH_BYTES and len(text) > 1:
            middle = len(text) // 2
            yield from pieces(text[:middle])
            yield from pieces(text[middle:])
        else:
            yield packed


def first_read(running_ms: int) -> str:
    return "--boot=0" if running_ms < DAY_MS else "--since=24 hours ago"


class SystemEvidence:
    def __init__(
        self, cursor_file: Path, snapshot: Snapshot, files: FileList | None = None,
    ) -> None:
        self.cursor_file = cursor_file
        self.snapshot = snapshot
        self.files = files
        self.files_sent = ""
        self.host_boot = kernel_boot()
        self.waiting: deque[Parcel] = deque()
        self.read_to = self._saved_cursor()
        self.stopping = Event()
        self.thread: Thread | None = None
        self.has_journal = True
        self.next_snapshot = 0.0

    def start(self) -> None:
        self.thread = Thread(target=self._run, name="system-evidence", daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.stopping.set()
        if self.thread is not None:
            self.thread.join(timeout=2)

    def _run(self) -> None:
        while not self.stopping.is_set():
            self.step(monotonic_ms() / 1000)
            self.stopping.wait(JOURNAL_SECONDS)

    def step(self, now: float) -> None:
        if now >= self.next_snapshot and not any(
            parcel.kind == "snapshot" for parcel in list(self.waiting)
        ):
            self.next_snapshot = now + SNAPSHOT_SECONDS
            self._send(self.snapshot())
        self._send_changed_files()
        while (
            self.has_journal and len(self.waiting) < WAITING_LIMIT
            and not self.stopping.is_set()
        ):
            if not self._read_journal():
                return

    def _saved_cursor(self) -> str:
        try:
            return self.cursor_file.read_text(encoding="utf-8").strip()
        except OSError:
            return ""

    def _read_journal(self) -> bool:
        place = f"--after-cursor={self.read_to}" if self.read_to else first_read(monotonic_ms())
        try:
            found = list(journal.lines(place, limit=READ_LINES))
        except (OSError, ValueError) as error:
            record("diagnostics", "journal_not_read", "failed", error=error, repeats=True)
            self.read_to = ""
            self.has_journal = not isinstance(error, journal.JournalMissing)
            return False
        rows: list[dict[str, object]] = []
        size = 0
        for line in found:
            row = asdict(line)
            length = len(json.dumps(row))
            if rows and size + length > BATCH_BYTES:
                self.waiting.append(Parcel("journal", rows, str(rows[-1]["cursor"])))
                rows, size = [], 0
            rows.append(row)
            size += length
        if rows:
            self.waiting.append(Parcel("journal", rows, str(rows[-1]["cursor"])))
            self.read_to = str(rows[-1]["cursor"])
        return len(found) >= READ_LINES

    def _send_changed_files(self) -> None:
        if self.files is None or any(
            row.get("name") == "content-files"
            for parcel in list(self.waiting) for row in parcel.rows
        ):
            return
        section = self.files()
        if section.content != self.files_sent:
            self.files_sent = section.content
            self._send([section])

    def _send(self, sections: list[device_snapshot.Section]) -> None:
        for section in sections:
            packed = list(pieces(section.content))
            for part, content in enumerate(packed):
                self.waiting.append(Parcel("snapshot", [{
                    "name": section.name, "collected_ms": section.collected_ms, "part": part,
                    "parts": len(packed), "content": content,
                }]))

    def next(self) -> dict[str, object] | None:
        if not self.waiting:
            return None
        parcel = self.waiting[0]
        if parcel.kind == "snapshot":
            return {"snapshot": parcel.rows}
        now = monotonic_ms()
        return {"journal": [
            {**row, "age_ms": max(0, now - int(str(row["mono_ms"])))
             if row["boot"] == self.host_boot else None}
            for row in parcel.rows
        ]}

    def delivered(self) -> None:
        parcel = self.waiting.popleft()
        if not parcel.cursor:
            return
        try:
            write_text(self.cursor_file, parcel.cursor, mode=0o600)
        except OSError as error:
            record("diagnostics", "cursor_not_saved", "failed", error=error, repeats=True)
