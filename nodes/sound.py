import time
from collections import deque
from dataclasses import dataclass
from threading import Event, Thread

from nodes.audio import BLOCK_MS, Mixer, Source
from nodes.light import Light
from shared.incidents import record


@dataclass
class Playback:
    started_ms: int | None = None
    finished: bool = False
    failed: bool = False
    cancelled: bool = False


Command = tuple[str, Source | None, float, Playback | None]


class Sound:
    def __init__(self, mixer: Mixer, light: Light) -> None:
        self.mixer = mixer
        self.current: Playback | None = None
        self.light = light
        self.commands: deque[Command] = deque()
        self.lights: deque[str] = deque()
        self.wanted: str | None = None
        self.stop_event = Event()
        self.thread: Thread | None = None
        self.failed = False

    def murmur(self, clip: Source | None, gain: float = 1.0) -> None:
        self.commands.append(("murmur", clip, gain, None))

    def play(self, clip: Source) -> Playback:
        if self.failed:
            return Playback(failed=True)
        playback = Playback()
        self.commands.append(("play", clip, 0.0, playback))
        return playback

    def stop(self, fade_ms: int) -> None:
        self.commands.append(("stop", None, float(fade_ms), None))

    def volume(self, volume: int) -> None:
        self.commands.append(("volume", None, float(volume), None))

    def show(self, state: str) -> None:
        if state != self.wanted:
            self.wanted = state
            self.lights.append(state)

    @property
    def silent(self) -> bool:
        return self.mixer.silent

    def step(self, now_ms: int) -> None:
        latest = None
        while self.lights:
            latest = self.lights.popleft()
        if latest is not None:
            self.light.show(latest)
        while self.commands:
            self._apply(*self.commands.popleft())
        if self.current is not None and self.current.cancelled:
            self._apply("stop", None, 0, None)
        before = self.mixer.next_ms
        try:
            self.mixer.pump(now_ms)
        except Exception:
            self.failed = True
            if self.current is not None:
                self.current.failed = True
            raise
        if self.current is not None and self.mixer.next_ms != before:
            if self.current.started_ms is None:
                self.current.started_ms = now_ms
            if not self.mixer.speaking:
                self.current.finished = True
                self.current = None

    def start(self) -> None:
        self.thread = Thread(target=self._run, name="sound", daemon=True)
        self.thread.start()

    def stopped_by(self, error: BaseException) -> None:
        self.failed = True
        record("audio", "output_failed", "failed", error=error)

    def close(self) -> None:
        self.stop_event.set()
        if self.thread is not None:
            self.thread.join(timeout=2)
        self.mixer.close()
        self.light.close()

    def _run(self) -> None:
        while not self.stop_event.is_set():
            now = time.monotonic_ns() // 1_000_000
            try:
                self.step(now)
            except (OSError, RuntimeError) as error:
                self.stopped_by(error)
                return
            elapsed = time.monotonic_ns() // 1_000_000 - now
            self.stop_event.wait(max(0.0, (BLOCK_MS - elapsed) / 1000))

    def _apply(
        self, kind: str, clip: Source | None, value: float, playback: Playback | None
    ) -> None:
        if kind == "murmur":
            self.mixer.set_murmur(clip, value)
        elif kind == "play" and clip is not None:
            if playback is not None and playback.cancelled:
                return
            if self.current is not None:
                self.current.failed = True
            self.current = playback
            self.mixer.play(clip)
        elif kind == "stop":
            if self.current is not None:
                self.current.failed = True
                self.current = None
            self.mixer.stop(int(value))
        elif kind == "volume":
            self.mixer.volume = int(value)
