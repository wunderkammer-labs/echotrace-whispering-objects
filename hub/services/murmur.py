import shutil
import subprocess
from pathlib import Path

from hub.services.assets import asset_path, write_asset
from shared.audio_format import SAMPLE_RATE

FFMPEG_TIMEOUT_S = 120
INPUT_FORMATS = "wav,w64,aiff,flac,mp3,ogg,mov"
PCM_FORMAT = ("-ac", "1", "-ar", str(SAMPLE_RATE), "-c:a", "pcm_s16le", "-f", "wav")
MURMUR_FILTER = (
    "lowpass=f=700,"
    "aecho=0.8:0.6:45|95|160:0.5|0.35|0.25,"
    "highpass=f=120,"
    "alimiter=limit=0.7"
)


class MurmurError(RuntimeError):
    pass


def ffmpeg() -> str:
    path = shutil.which("ffmpeg")
    if path is None:
        raise MurmurError("ffmpeg is not installed on the hub")
    return path


def convert(
    source: Path, target: Path, audio_filter: str | None = None, *,
    limit_seconds: int | None = None, timeout: float = FFMPEG_TIMEOUT_S,
) -> None:
    command = [ffmpeg(), "-nostdin", "-hide_banner", "-loglevel", "error", "-y"]
    command += ["-protocol_whitelist", "file", "-format_whitelist", INPUT_FORMATS]
    command += ["-threads", "1", "-filter_threads", "1", "-i", f"file:{source}"]
    command += ["-vn", "-map_metadata", "-1"]
    if audio_filter is not None:
        command += ["-af", audio_filter]
    if limit_seconds is not None:
        command += ["-t", str(limit_seconds)]
    command += [*PCM_FORMAT, f"file:{target}"]
    try:
        subprocess.run(command, check=True, capture_output=True, timeout=timeout)
    except subprocess.CalledProcessError as error:
        detail = error.stderr.decode("utf-8", "replace").strip()
        raise MurmurError(f"ffmpeg could not read the audio: {detail}") from error
    except subprocess.TimeoutExpired as error:
        raise MurmurError("ffmpeg took too long to prepare the audio") from error


def prepare(root: Path, source: Path, work: Path, limit: int) -> tuple[str, str]:
    whisper = work / "whisper.wav"
    murmur = work / "murmur.wav"
    convert(source, whisper)
    convert(whisper, murmur, MURMUR_FILTER)
    with whisper.open("rb") as stream:
        whisper_digest, _ = write_asset(root, stream, limit)
    with murmur.open("rb") as stream:
        murmur_digest, _ = write_asset(root, stream, limit)
    return whisper_digest, murmur_digest


def murmur_for(root: Path, whisper_digest: str, work: Path, limit: int) -> str:
    target = work / "murmur.wav"
    convert(asset_path(root, whisper_digest), target, MURMUR_FILTER)
    with target.open("rb") as stream:
        digest, _ = write_asset(root, stream, limit)
    return digest
