import wave
from array import array
from pathlib import Path
from typing import Any

import pytest

from nodes.audio import RATE, Clip, FileOutput, Mixer, NullOutput, open_output


def tone(seconds: float, amplitude: int = 8000) -> Clip:
    frames = int(RATE * seconds)
    samples = array("h", [amplitude if index % 2 else -amplitude for index in range(frames)])
    return Clip(samples)


def write_wav(path: Path, samples: Any, rate: int = RATE, width: int = 2) -> Path:
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(width)
        out.setframerate(rate)
        out.writeframes(samples.tobytes())
    return path


def test_pcm_loads_and_reports_its_length(tmp_path: Path) -> None:
    path = write_wav(tmp_path / "clip.wav", array("h", [100] * RATE))
    clip = Clip.load(path)
    assert clip.duration_ms == 1000
    assert len(clip.take(10)) == 10


def test_a_bad_format_is_refused(tmp_path: Path) -> None:
    path = write_wav(tmp_path / "clip.wav", array("h", [100] * RATE), rate=16_000)
    with pytest.raises(ValueError, match="mono 16-bit"):
        Clip.load(path)


def test_the_mixer_writes_one_block_each_twenty_milliseconds() -> None:
    output = NullOutput()
    mixer = Mixer(output)
    mixer.set_murmur(tone(0.1))
    mixer.pump(100)
    assert output.blocks == 5


def test_a_late_clock_does_not_render_a_backlog() -> None:
    output = NullOutput()
    mixer = Mixer(output)
    mixer.set_murmur(tone(0.1))
    mixer.pump(1_000_000)
    assert output.blocks == 1


def test_the_volume_scales_the_mixed_samples() -> None:
    mixed: list[bytes] = []

    class Capture(NullOutput):
        def write(self, block: bytes) -> None:
            mixed.append(block)

    mixer = Mixer(Capture(), volume=50)
    mixer.set_murmur(tone(0.1, amplitude=10_000))
    mixer.pump(20)
    samples = array("h")
    samples.frombytes(mixed[0])
    assert max(samples) == 5000


def test_a_fade_reaches_silence_and_stays_there() -> None:
    output = NullOutput()
    mixer = Mixer(output)
    mixer.play(tone(2))
    mixer.pump(20)
    mixer.stop(fade_ms=500)
    for now in range(100, 2001, 100):
        mixer.pump(now)
    first = output.blocks
    for now in range(2100, 3001, 100):
        mixer.pump(now)
    assert output.blocks == first


def test_stopping_fades_the_whisper_not_just_the_murmur() -> None:
    blocks: list[bytes] = []

    class Capture(NullOutput):
        def write(self, block: bytes) -> None:
            blocks.append(block)

    mixer = Mixer(Capture())
    mixer.play(tone(2, amplitude=10_000))
    mixer.pump(20)
    mixer.stop(fade_ms=500)
    mixer.pump(40)
    last = array("h")
    last.frombytes(blocks[-1])
    assert max(last) > 0


def test_a_whisper_ends_but_the_murmur_keeps_looping() -> None:
    mixer = Mixer(NullOutput())
    mixer.set_murmur(tone(0.1))
    mixer.play(tone(0.2))
    mixer.pump(1000)
    assert mixer.speaking is False
    assert mixer.silent is False


def test_a_missing_audio_device_falls_back_and_reports_a_fault(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(*_args: object) -> None:
        raise OSError("no portaudio")

    monkeypatch.setattr("nodes.audio.SoundDeviceOutput", broken)
    sink, faulty = open_output({"device": "sounddevice"})
    assert isinstance(sink, NullOutput)
    assert faulty is True


def test_the_null_device_reports_no_fault() -> None:
    sink, faulty = open_output({})
    assert isinstance(sink, NullOutput)
    assert faulty is False


def test_the_file_output_writes_a_wav(tmp_path: Path) -> None:
    path = tmp_path / "out.wav"
    mixer = Mixer(FileOutput(path))
    mixer.play(tone(0.1))
    mixer.pump(100)
    mixer.close()
    with wave.open(str(path), "rb") as source:
        assert source.getnframes() > 0
        assert source.getframerate() == RATE
