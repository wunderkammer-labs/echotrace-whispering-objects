import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from threading import Event, Thread

from nodes.beacons import Reading
from nodes.sensing import DistanceSource
from nodes.zones import FAR_READING_MM
from shared.incidents import record

QUEUE_LIMIT = 256
DISTANCE_MS = 50
BEACON_MS = 250

Beacons = Callable[[int], list[Reading]]


@dataclass(frozen=True)
class Sample:
    at_ms: int
    token: str | None
    value: float


class Sense:
    def __init__(self, source: DistanceSource, beacons: Beacons | None = None) -> None:
        self.source = source
        self.beacons = beacons
        self.queue: deque[Sample] = deque(maxlen=QUEUE_LIMIT)
        self.window: dict[str, list[float]] = {}
        self.next_distance_ms: int | None = None
        self.next_beacon_ms: int | None = None
        self.failed = False
        self.stop_event = Event()
        self.thread: Thread | None = None

    def step(self, now_ms: int) -> None:
        if self.beacons is not None:
            for reading in self.beacons(now_ms):
                self.window.setdefault(reading.token, []).append(reading.rssi)
        if self.next_distance_ms is None or now_ms >= self.next_distance_ms:
            self.next_distance_ms = now_ms + DISTANCE_MS
            self.queue.append(Sample(now_ms, None, self._distance()))
        if self.next_beacon_ms is None or now_ms >= self.next_beacon_ms:
            self.next_beacon_ms = now_ms + BEACON_MS
            for token, levels in self.window.items():
                self.queue.append(Sample(now_ms, token, sum(levels) / len(levels)))
            self.window = {}

    def drain(self) -> list[Sample]:
        samples: list[Sample] = []
        while self.queue:
            samples.append(self.queue.popleft())
        return samples

    def start(self) -> None:
        self.thread = Thread(target=self._run, name="sense", daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        if self.thread is not None:
            self.thread.join(timeout=2)
        self.source.close()

    def _run(self) -> None:
        while not self.stop_event.is_set():
            now = time.monotonic_ns() // 1_000_000
            self.step(now)
            self.stop_event.wait(max(0.0, (now + DISTANCE_MS - self._now()) / 1000))

    def _now(self) -> int:
        return time.monotonic_ns() // 1_000_000

    def _distance(self) -> float:
        try:
            reading = self.source.read_mm()
        except OSError as error:
            record("sensor", "distance_failed", "failed", error=error, repeats=True)
            self.failed = True
            reading = None
        return float(FAR_READING_MM if reading is None else reading)
