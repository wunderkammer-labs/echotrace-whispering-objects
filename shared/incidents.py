import json
import logging
import re
import sys
import threading
import time
import traceback
from collections import deque
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import TracebackType
from uuid import uuid4

INFORMATION, WARNING, ERROR = "Information", "Warning", "Error"
LEVELS = (INFORMATION, WARNING, ERROR)
LEVEL_OF = {
    "failed": ERROR, "lost": ERROR, "refused": WARNING, "unknown": WARNING, "ignored": WARNING,
    "retry": WARNING,
}
DETAIL_BYTES = 16 * 1024
CONTEXT_BYTES = 1_000
UNPRINTABLE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
REPEAT_MS = 60_000
CLOCK_JUMP_MS = 2_000
QUEUE_LIMIT = 2_000
KERNEL_BOOT = Path("/proc/sys/kernel/random/boot_id")


def wall_ms() -> int:
    return time.time_ns() // 1_000_000


def monotonic_ms() -> int:
    return time.monotonic_ns() // 1_000_000


def kernel_boot() -> str:
    try:
        return KERNEL_BOOT.read_text(encoding="ascii").strip()
    except OSError:
        return str(uuid4())


def describe(error: BaseException) -> str:
    chain: list[str] = []
    seen: set[int] = set()
    current: BaseException | None = error
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        chain.append(
            "".join(traceback.format_exception(
                type(current), current, current.__traceback__, chain=False,
            )).strip()
        )
        current = current.__cause__ or current.__context__
    return "\n\nThis led to:\n\n".join(reversed(chain))


def shortened(text: str, limit: int = DETAIL_BYTES) -> str:
    data = UNPRINTABLE.sub("\ufffd", text).encode("utf-8", "replace")
    if len(data) <= limit:
        return data.decode("utf-8")
    half = (limit - 80) // 2
    start = data[:half].decode("utf-8", "ignore")
    end = data[-half:].decode("utf-8", "ignore")
    return f"{start}\n[{len(data) - 2 * half} bytes not kept]\n{end}"


def _bounded(value: object) -> object:
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return shortened(value if isinstance(value, str) else str(value), CONTEXT_BYTES)


@dataclass
class Record:
    boot: str
    seq: int
    wall_ms: int
    mono_ms: int
    level: str
    component: str
    event: str
    outcome: str
    reason: str = ""
    attempt: str = ""
    detail: str = ""
    context: dict[str, object] = field(default_factory=dict)
    count: int = 1
    last_wall_ms: int = 0


class Recorder:
    def __init__(
        self,
        limit: int = QUEUE_LIMIT,
        wall: Callable[[], int] = wall_ms,
        mono: Callable[[], int] = monotonic_ms,
    ) -> None:
        self.boot = str(uuid4())
        self.host_boot = kernel_boot()
        self.limit = limit
        self.wall = wall
        self.mono = mono
        self.offset = wall() - mono()
        self.sequence = 0
        self.lost = 0
        self.queue: deque[Record] = deque()
        self.repeating: dict[str, tuple[int, Record | None]] = {}
        self.lock = threading.RLock()

    def record(
        self,
        component: str,
        event: str,
        outcome: str,
        *,
        level: str | None = None,
        reason: str = "",
        attempt: str = "",
        error: BaseException | None = None,
        detail: str = "",
        repeats: bool = False,
        count: int = 1,
        more: Mapping[str, object] | None = None,
        **context: object,
    ) -> None:
        if error is not None:
            reason = reason or type(error).__name__
            detail = "\n\n".join(part for part in (detail, describe(error)) if part)
        now, mono = self.wall(), self.mono()
        saved = Record(
            self.boot, 0, now, mono, level or LEVEL_OF.get(outcome, INFORMATION),
            component, event, outcome, reason, attempt, shortened(detail),
            {key: _bounded(value) for key, value in {**(more or {}), **context}.items()},
            count, now,
        )
        with self.lock:
            if repeats and self._repeated(saved):
                return
            self._append(saved)

    def take(self, everything: bool = False) -> list[Record]:
        with self.lock:
            self._notice_clock_change()
            now = self.mono()
            for key, (started, waiting) in list(self.repeating.items()):
                if everything or now - started >= REPEAT_MS:
                    del self.repeating[key]
                    if waiting is not None:
                        self._append(waiting)
            taken = list(self.queue)
            self.queue.clear()
            if self.lost:
                count, self.lost = self.lost, 0
                self.record("diagnostics", "records_lost", "lost", reason="queue_full", count=count)
                taken.extend(self.queue)
                self.queue.clear()
            return taken

    def _notice_clock_change(self) -> None:
        now, mono = self.wall(), self.mono()
        before, self.offset = mono + self.offset, now - mono
        if abs(now - before) >= CLOCK_JUMP_MS:
            self.record("service", "clock_change", "ok", before_ms=before, after_ms=now)

    def give_back(self, records: Iterable[Record]) -> None:
        with self.lock:
            self.queue.extendleft(reversed(list(records)))
            while len(self.queue) > self.limit:
                self.queue.pop()
                self.lost += 1

    def _append(self, saved: Record) -> None:
        if len(self.queue) >= self.limit:
            self.lost += saved.count
            return
        self.sequence += 1
        saved.seq = self.sequence
        self.queue.append(saved)

    def _repeated(self, saved: Record) -> bool:
        key = json.dumps(
            [saved.component, saved.event, saved.outcome, saved.reason, saved.attempt,
             saved.context],
            sort_keys=True, default=str,
        )
        started, waiting = self.repeating.get(key, (None, None))
        if started is None or saved.mono_ms - started >= REPEAT_MS:
            if waiting is not None:
                self._append(waiting)
            self.repeating[key] = (saved.mono_ms, None)
            return False
        if waiting is None:
            self.repeating[key] = (started, saved)
        else:
            waiting.count += saved.count
            waiting.last_wall_ms = saved.wall_ms
        return True


class RecordHandler(logging.Handler):
    def __init__(self, recorder: Recorder) -> None:
        super().__init__(logging.WARNING)
        self.recorder = recorder

    def emit(self, entry: logging.LogRecord) -> None:
        error = entry.exc_info[1] if entry.exc_info else None
        if error is not None and error.__dict__.get("already_recorded"):
            return
        self.recorder.record(
            entry.name, "logged", "failed" if entry.levelno >= logging.ERROR else "noted",
            level=ERROR if entry.levelno >= logging.ERROR else WARNING,
            detail=entry.getMessage(), error=error, repeats=True,
            place=f"{entry.module}:{entry.lineno}",
        )


RECORDER = Recorder()
record = RECORDER.record


def capture_program_errors(component: str) -> None:
    root = logging.getLogger()
    if not any(isinstance(handler, RecordHandler) for handler in root.handlers):
        if not root.handlers:
            root.addHandler(logging.StreamHandler())
        root.addHandler(RecordHandler(RECORDER))
    shown = threading.excepthook

    def uncaught_in_thread(failure: threading.ExceptHookArgs) -> None:
        if failure.exc_value is not None:
            record(
                component, "thread_stopped", "failed", error=failure.exc_value,
                thread=failure.thread.name if failure.thread else "",
            )
        shown(failure)

    threading.excepthook = uncaught_in_thread
    reported = sys.excepthook

    def uncaught(
        kind: type[BaseException], error: BaseException, trace: TracebackType | None
    ) -> None:
        record(component, "service_failed", "failed", error=error)
        reported(kind, error, trace)

    sys.excepthook = uncaught
