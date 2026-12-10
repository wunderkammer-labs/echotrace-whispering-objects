import time
from collections import deque
from threading import Event, Thread

from nodes.audio import BLOCK_MS, Mixer, Source
from nodes.light import Light

Command = tuple[str, Source | None, float]


class Sound:
    def __init__(self, mixer: Mixer, light: Light) -> None:
        self.mixer = mixer
        self.light = light
        self.commands: deque[Command] = deque()
        self.lights: deque[str] = deque()
        self.wanted: str | None = None
        self.stop_event = Event()
        self.thread: Thread | None = None

    def murmur(self, clip: Source | None, gain: float = 1.0) -> None:
        self.commands.append(("murmur", clip, gain))

    def play(self, clip: Source) -> None:
        self.commands.append(("play", clip, 0.0))

    def stop(self, fade_ms: int) -> None:
        self.commands.append(("stop", None, float(fade_ms)))

    def volume(self, volume: int) -> None:
        self.commands.append(("volume", None, float(volume)))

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
        self.mixer.pump(now_ms)

    def start(self) -> None:
        self.thread = Thread(target=self._run, name="sound", daemon=True)
        self.thread.start()

    def close(self) -> None:
        self.stop_event.set()
        if self.thread is not None:
            self.thread.join(timeout=2)
        self.mixer.close()
        self.light.close()

    def _run(self) -> None:
        while not self.stop_event.is_set():
            now = time.monotonic_ns() // 1_000_000
            self.step(now)
            elapsed = time.monotonic_ns() // 1_000_000 - now
            self.stop_event.wait(max(0.0, (BLOCK_MS - elapsed) / 1000))

    def _apply(self, kind: str, clip: Source | None, value: float) -> None:
        if kind == "murmur":
            self.mixer.set_murmur(clip, value)
        elif kind == "play" and clip is not None:
            self.mixer.play(clip)
        elif kind == "stop":
            self.mixer.stop(int(value))
        elif kind == "volume":
            self.mixer.volume = int(value)
