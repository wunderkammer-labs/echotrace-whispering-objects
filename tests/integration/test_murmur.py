from __future__ import annotations

import math
import wave
from array import array
from pathlib import Path

import pytest

from hub.services.murmur import MurmurError, murmur_for, prepare
from tests.integration.transport_fixture import require

pytestmark = pytest.mark.slow

LIMIT = 50 << 20


def speechlike(path: Path, rate: int = 44_100, seconds: float = 1.5) -> Path:
    frames = array(
        "h",
        (
            int(9000 * math.sin(2 * math.pi * 220 * n / rate))
            + int(6000 * math.sin(2 * math.pi * 3100 * n / rate))
            for n in range(int(rate * seconds))
        ),
    )
    with wave.open(str(path), "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(rate)
        stereo = array("h")
        for sample in frames:
            stereo.extend((sample, sample))
        out.writeframes(stereo.tobytes())
    return path


def pcm(path: Path) -> tuple[int, int, int, array[int]]:
    with wave.open(str(path), "rb") as source:
        samples = array("h")
        samples.frombytes(source.readframes(source.getnframes()))
        return source.getnchannels(), source.getsampwidth(), source.getframerate(), samples


def high_share(samples: array[int]) -> float:
    rough = sum(abs(samples[i] - samples[i - 1]) for i in range(1, len(samples)))
    level = sum(abs(sample) for sample in samples) or 1
    return rough / level


def test_the_hub_prepares_a_whisper_and_its_murmur(tmp_path: Path) -> None:
    require("ffmpeg")
    root = tmp_path / "assets"
    work = tmp_path / "work"
    work.mkdir()
    whisper_digest, murmur_digest = prepare(root, speechlike(tmp_path / "in.wav"), work, LIMIT)
    assert whisper_digest != murmur_digest
    whisper = pcm(root / whisper_digest)
    murmur = pcm(root / murmur_digest)
    assert whisper[:3] == (1, 2, 22_050)
    assert murmur[:3] == (1, 2, 22_050)
    assert len(murmur[3]) >= len(whisper[3])
    assert high_share(murmur[3]) < high_share(whisper[3]) / 2


def test_the_murmur_is_the_same_file_every_time(tmp_path: Path) -> None:
    require("ffmpeg")
    root = tmp_path / "assets"
    work = tmp_path / "work"
    work.mkdir()
    whisper_digest, murmur_digest = prepare(root, speechlike(tmp_path / "in.wav"), work, LIMIT)
    assert murmur_for(root, whisper_digest, work, LIMIT) == murmur_digest


def test_audio_ffmpeg_cannot_read_is_refused(tmp_path: Path) -> None:
    require("ffmpeg")
    broken = tmp_path / "broken.wav"
    broken.write_bytes(b"not audio")
    work = tmp_path / "work"
    work.mkdir()
    with pytest.raises(MurmurError):
        prepare(tmp_path / "assets", broken, work, LIMIT)


def test_a_file_list_cannot_make_ffmpeg_read_other_files(tmp_path: Path) -> None:
    require("ffmpeg")
    speechlike(tmp_path / "other.wav")
    upload = tmp_path / "upload.wav"
    upload.write_text("ffconcat version 1.0\nfile 'other.wav'\n")
    work = tmp_path / "work"
    work.mkdir()
    with pytest.raises(MurmurError):
        prepare(tmp_path / "assets", upload, work, LIMIT)
