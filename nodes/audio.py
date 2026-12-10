import wave
from array import array
from pathlib import Path
from typing import Any, Protocol

BLOCK_MS = 20
RATE = 22_050
WIDTH = 2
CHANNELS = 1
MAX_SAMPLE = 32_767
MIN_SAMPLE = -32_768


class Output(Protocol):
    def write(self, block: bytes) -> None: ...

    def close(self) -> None: ...


class NullOutput:
    def __init__(self) -> None:
        self.blocks = 0

    def write(self, block: bytes) -> None:
        self.blocks += 1

    def close(self) -> None:
        pass


class FileOutput:
    def __init__(self, path: Path) -> None:
        self.writer = wave.open(str(path), "wb")
        self.writer.setnchannels(CHANNELS)
        self.writer.setsampwidth(WIDTH)
        self.writer.setframerate(RATE)

    def write(self, block: bytes) -> None:
        self.writer.writeframes(block)

    def close(self) -> None:
        self.writer.close()


class SoundDeviceOutput:
    def __init__(self, device: str | None = None) -> None:
        import sounddevice  # type: ignore[import-not-found]

        self.stream = sounddevice.RawOutputStream(
            samplerate=RATE, channels=CHANNELS, dtype="int16", device=device
        )
        self.stream.start()

    def write(self, block: bytes) -> None:
        self.stream.write(block)

    def close(self) -> None:
        self.stream.stop()
        self.stream.close()


class Source(Protocol):
    @property
    def duration_ms(self) -> int: ...

    @property
    def exhausting(self) -> bool: ...

    def rewind(self) -> None: ...

    def take(self, frames: int) -> Any: ...


class Clip:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.reader = wave.open(str(path), "rb")
        if (
            self.reader.getnchannels() != CHANNELS
            or self.reader.getsampwidth() != WIDTH
            or self.reader.getframerate() != RATE
        ):
            self.reader.close()
            raise ValueError("Expected mono 16-bit PCM at 22,050 Hz")
        self.frames = self.reader.getnframes()
        self.offset = 0

    @classmethod
    def load(cls, path: Path) -> "Clip":
        return cls(path)

    @property
    def duration_ms(self) -> int:
        return round(self.frames * 1000 / RATE)

    def rewind(self) -> None:
        self.reader.rewind()
        self.offset = 0

    def take(self, frames: int) -> Any:
        chunk = array("h")
        if self.offset < self.frames:
            chunk.frombytes(self.reader.readframes(min(frames, self.frames - self.offset)))
            self.offset += len(chunk)
        return chunk

    @property
    def exhausting(self) -> bool:
        return self.offset >= self.frames

    def close(self) -> None:
        self.reader.close()


class Mixer:
    def __init__(self, output: Output, volume: int = 100) -> None:
        if not 0 <= volume <= 100:
            raise ValueError("Volume must be between 0 and 100")
        self.output = output
        self.volume = volume
        self.block_ms = BLOCK_MS
        self.frames = RATE * BLOCK_MS // 1000
        self.murmur: Source | None = None
        self.whisper: Source | None = None
        self.running = False
        self.speaking = False
        self.stopping = False
        self.fade_ms = 0
        self.fade_left_ms = 0
        self.next_ms = 0
        self.silent = True

    def set_murmur(self, clip: Source | None) -> None:
        self.murmur = clip
        if clip is not None:
            self.running = True
            self.silent = False

    def play(self, whisper: Source) -> None:
        whisper.rewind()
        self.whisper = whisper
        self.speaking = True
        self.stopping = False
        self.running = True
        self.fade_left_ms = 0
        self.silent = False

    def stop(self, fade_ms: int = 5000) -> None:
        self.fade_ms = fade_ms
        self.fade_left_ms = fade_ms
        self.stopping = True
        self.running = False

    def pump(self, now_ms: int) -> None:
        if now_ms - self.next_ms > 1000:
            self.next_ms = now_ms - self.block_ms
            self.fade_left_ms = 0
            self.stopping = False
            self.speaking = False
            self.whisper = None
        while self.next_ms + self.block_ms <= now_ms:
            self.next_ms += self.block_ms
            self._block()

    def close(self) -> None:
        self.output.close()

    def _block(self) -> None:
        fade = self.fade_left_ms
        if fade > 0:
            gain = fade / self.fade_ms if self.fade_ms else 0.0
            self.fade_left_ms = max(0, self.fade_left_ms - self.block_ms)
        elif self.running:
            gain = 1.0
        else:
            self.silent = True
            return
        murmur = self._murmur_block() if self.murmur is not None else None
        whisper = self._whisper_block() if self.whisper is not None else None
        if murmur is None and whisper is None:
            self.silent = True
            return
        self.silent = False
        self.output.write(self._mix(murmur, whisper, gain * self.volume / 100))
        if self.whisper is not None and self.whisper.exhausting:
            self.speaking = False
            self.whisper = None
            if self.murmur is None:
                self.running = False
        if self.fade_left_ms == 0 and self.stopping:
            self.stopping = False
            self.speaking = False
            self.whisper = None
            self.silent = True

    def _murmur_block(self) -> Any | None:
        assert self.murmur is not None
        if self.murmur.exhausting:
            self.murmur.rewind()
        chunk = self.murmur.take(self.frames)
        if len(chunk) < self.frames:
            self.murmur.rewind()
            chunk.extend(self.murmur.take(self.frames - len(chunk)))
        return chunk

    def _whisper_block(self) -> Any | None:
        assert self.whisper is not None
        chunk = self.whisper.take(self.frames) if self.speaking else None
        return chunk or None

    def _mix(self, murmur: Any | None, whisper: Any | None, gain: float) -> bytes:
        length = max(len(murmur or ()), len(whisper or ()))
        mixed = array("h", bytes(WIDTH * length))
        for index in range(length):
            total = 0
            if murmur is not None and index < len(murmur):
                total += murmur[index]
            if whisper is not None and index < len(whisper):
                total += whisper[index]
            scaled = round(total * gain)
            mixed[index] = max(MIN_SAMPLE, min(MAX_SAMPLE, scaled))
        return mixed.tobytes()


def open_output(config: dict[str, object]) -> tuple[Output, bool]:
    if config.get("device") != "sounddevice":
        return NullOutput(), False
    name = config.get("name")
    try:
        return SoundDeviceOutput(name if isinstance(name, str) else None), False
    except Exception:
        return NullOutput(), True
