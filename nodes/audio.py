import wave
from array import array
from pathlib import Path
from typing import Any, Protocol

from shared.audio_format import SAMPLE_RATE
from shared.incidents import record

BLOCK_MS = 20
WIDTH = 2
CHANNELS = 1
MAX_SAMPLE = 32_767
MIN_SAMPLE = -32_768
MURMUR_RAMP_MS = 1500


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
        self.writer.setframerate(SAMPLE_RATE)

    def write(self, block: bytes) -> None:
        self.writer.writeframes(block)

    def close(self) -> None:
        self.writer.close()


class SoundDeviceOutput:
    def __init__(self, device: str | None = None) -> None:
        import sounddevice  # type: ignore[import-not-found]

        selected: str | int | None = device
        if isinstance(device, str) and device.lower() == "usb":
            selected = next(
                (
                    index for index, item in enumerate(sounddevice.query_devices())
                    if item.get("max_output_channels", 0) > 0
                    and "usb" in str(item.get("name", "")).lower()
                ),
                None,
            )
            if selected is None:
                raise OSError("No USB audio output device")
        self.stream = sounddevice.RawOutputStream(
            samplerate=SAMPLE_RATE, channels=CHANNELS, dtype="int16", device=selected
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
            or self.reader.getframerate() != SAMPLE_RATE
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
        return round(self.frames * 1000 / SAMPLE_RATE)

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
        self.frames = SAMPLE_RATE * BLOCK_MS // 1000
        self.murmur: Source | None = None
        self.murmur_gain = 0.0
        self.murmur_target = 0.0
        self.whisper: Source | None = None
        self.speaking = False
        self.fade_ms = 0
        self.fade_left_ms = 0
        self.next_ms = 0
        self.silent = True

    def set_murmur(self, clip: Source | None, gain: float = 1.0) -> None:
        if clip is None:
            self.murmur_target = 0.0
            return
        if not 0.0 <= gain <= 1.0:
            raise ValueError("Murmur gain must be between 0 and 1")
        if clip is not self.murmur:
            if self.murmur is None:
                self.murmur_gain = 0.0
            self.murmur = clip
        self.murmur_target = gain

    def play(self, whisper: Source) -> None:
        whisper.rewind()
        self.whisper = whisper
        self.speaking = True
        self.fade_left_ms = 0
        self.fade_ms = 0

    def stop(self, fade_ms: int = 5000) -> None:
        if not self.speaking or self.fade_left_ms:
            return
        self.fade_ms = max(self.block_ms, fade_ms)
        self.fade_left_ms = self.fade_ms

    def pump(self, now_ms: int) -> None:
        if now_ms - self.next_ms > 1000:
            self.next_ms = now_ms - self.block_ms
            if self.fade_left_ms:
                self._end_whisper()
        while self.next_ms + self.block_ms <= now_ms:
            self.next_ms += self.block_ms
            self._block()

    def close(self) -> None:
        self.output.close()

    def _block(self) -> None:
        whisper_gain = 1.0
        if self.fade_left_ms:
            whisper_gain = self.fade_left_ms / self.fade_ms
            self.fade_left_ms = max(0, self.fade_left_ms - self.block_ms)
        murmur_gain = self._ramp_murmur()
        murmur = self._murmur_block() if self.murmur is not None else None
        whisper = self.whisper.take(self.frames) if self.whisper is not None else None
        faded = self.fade_ms > 0 and self.fade_left_ms == 0
        if self.whisper is not None and (self.whisper.exhausting or faded):
            self._end_whisper()
        if not murmur and not whisper:
            self.silent = True
            return
        self.silent = False
        scale = self.volume / 100
        self.output.write(
            self._mix(murmur, murmur_gain * scale, whisper, whisper_gain * scale)
        )

    def _end_whisper(self) -> None:
        self.whisper = None
        self.speaking = False
        self.fade_left_ms = 0
        self.fade_ms = 0

    def _ramp_murmur(self) -> float:
        step = self.block_ms / MURMUR_RAMP_MS
        gain = self.murmur_gain
        if gain < self.murmur_target:
            gain = min(self.murmur_target, gain + step)
        elif gain > self.murmur_target:
            gain = max(self.murmur_target, gain - step)
        if gain == 0.0 and self.murmur_target == 0.0:
            self.murmur = None
        self.murmur_gain = gain
        return gain

    def _murmur_block(self) -> Any:
        assert self.murmur is not None
        if self.murmur.exhausting:
            self.murmur.rewind()
        chunk = self.murmur.take(self.frames)
        if len(chunk) < self.frames:
            self.murmur.rewind()
            chunk.extend(self.murmur.take(self.frames - len(chunk)))
        return chunk

    def _mix(
        self, murmur: Any | None, murmur_gain: float, whisper: Any | None, whisper_gain: float
    ) -> bytes:
        length = max(len(murmur or ()), len(whisper or ()))
        mixed = array("h", bytes(WIDTH * length))
        for index in range(length):
            total = 0.0
            if murmur is not None and index < len(murmur):
                total += murmur[index] * murmur_gain
            if whisper is not None and index < len(whisper):
                total += whisper[index] * whisper_gain
            mixed[index] = max(MIN_SAMPLE, min(MAX_SAMPLE, round(total)))
        return mixed.tobytes()


def open_output(config: dict[str, object]) -> tuple[Output, bool]:
    if config.get("device") != "sounddevice":
        return NullOutput(), False
    name = config.get("name")
    try:
        return SoundDeviceOutput(name if isinstance(name, str) else None), False
    except Exception as error:
        record("audio", "output_unavailable", "failed", error=error, device=name)
        return NullOutput(), True
