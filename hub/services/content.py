import io
import shutil
import sqlite3
import subprocess
import tempfile
import time
import wave
from pathlib import Path
from typing import IO
from uuid import uuid4

from hub.db.store import mutation
from hub.services import staging
from hub.services.activity import log_activity
from hub.services.assets import record_asset, write_asset
from hub.services.murmur import MURMUR_FILTER, MurmurError, convert
from hub.services.time import Moment

AUDIO_SIZE_LIMIT = 100 * 1024 * 1024
AUDIO_MS_LIMIT = 30 * 60 * 1000
TRANSCRIPT_SIZE_LIMIT = 1024 * 1024
AUDIO_MEDIA = "audio/wav"
TEXT_MEDIA = "text/plain; charset=utf-8"


class ContentError(ValueError):
    pass


def _duration_ms(path: Path) -> int:
    with wave.open(str(path)) as audio:
        return int(round(audio.getnframes() / audio.getframerate() * 1000))


_KEEP = object()


def _install(
    db: sqlite3.Connection,
    *,
    object_id: str,
    language_id: str,
    purpose: str,
    audio_digest: object = _KEEP,
    transcript_digest: object = _KEEP,
    murmur_digest: object = _KEEP,
    audio_name: object = _KEEP,
    audio_ms: object = _KEEP,
    actor_id: str | None,
    now: Moment,
) -> None:
    with mutation(db):
        current = db.execute(
            "SELECT audio_digest, transcript_digest, murmur_digest, audio_name, audio_ms"
            " FROM content_revision"
            " WHERE object_id=? AND language_id=? AND purpose=? AND current=1",
            (object_id, language_id, purpose),
        ).fetchone()

        def value(new: object, column: str) -> object:
            if new is not _KEEP:
                return new
            return current[column] if current else None

        db.execute(
            "UPDATE content_revision SET current=0"
            " WHERE object_id=? AND language_id=? AND purpose=?",
            (object_id, language_id, purpose),
        )
        db.execute(
            "INSERT INTO content_revision (id, story_id, object_id, language_id, purpose,"
            " audio_digest, transcript_digest, murmur_digest, audio_name, audio_ms,"
            " saved_ms, current)"
            " VALUES (?, (SELECT story_id FROM object WHERE id=?), ?, ?, ?,"
            " ?, ?, ?, ?, ?, ?, 1)",
            (
                str(uuid4()),
                object_id,
                object_id,
                language_id,
                purpose,
                value(audio_digest, "audio_digest"),
                value(transcript_digest, "transcript_digest"),
                value(murmur_digest, "murmur_digest"),
                value(audio_name, "audio_name"),
                value(audio_ms, "audio_ms"),
                now.wall_ms,
            ),
        )
        db.execute("UPDATE installation SET content_epoch=content_epoch+1 WHERE id=1")
        recording_changed = (
            audio_digest is not _KEEP
            and audio_digest is not None
            and (current is None or audio_digest != current["audio_digest"])
        )
        if purpose == "whisper" and recording_changed:
            db.execute(
                "INSERT OR IGNORE INTO whisper_update VALUES (?,?)", (object_id, now.wall_ms),
            )
        log_activity(
            db,
            now.wall_ms,
            "object_content_saved",
            {
                "object": object_id,
                "language": language_id,
                "purpose": purpose,
                "kind": "audio" if audio_digest is not _KEEP else "transcript",
                "recording_changed": recording_changed,
            },
            actor_id=actor_id,
        )


def reclaim_revisions(db: sqlite3.Connection, assets: Path) -> None:
    with mutation(db):
        stale = db.execute(
            "DELETE FROM content_revision WHERE current=0"
            " AND NOT EXISTS (SELECT 1 FROM playback_fact p"
            " WHERE p.revision_id=content_revision.id AND p.ended_ms IS NULL)"
            " AND NOT EXISTS (SELECT 1 FROM placement_fact f"
            " WHERE f.selected_revision_id=content_revision.id AND f.removed_ms IS NULL)"
            " RETURNING audio_digest, transcript_digest, murmur_digest"
        ).fetchall()
        for row in stale:
            for digest in row:
                if digest:
                    staging.release_asset(db, assets, digest)
    staging.collect_released(db, assets)


AUDIO_FORMATS = {
    ".wav": ("wav", frozenset()),
    ".mp3": ("mp3", frozenset(("mp3",))),
    ".flac": ("flac", frozenset(("flac",))),
    ".m4a": ("mov", frozenset(("aac",))),
}


NOT_A_RECORDING = "That file isn’t a recording the hub can read. Use a WAV, MP3, FLAC or M4A file."


def prepare_audio(
    source: Path, name: str, work: Path, purpose: str
) -> tuple[Path, Path | None, int]:
    choice = AUDIO_FORMATS.get(Path(name).suffix.lower())
    if choice is None:
        raise ContentError("Upload a WAV, MP3, FLAC or unprotected AAC recording in an M4A file.")
    if not staging.MEDIA_WORK.acquire(blocking=False):
        raise ContentError("Another file is being prepared. Try again in a moment.")
    deadline = time.monotonic() + 120
    try:
        probe = shutil.which("ffprobe")
        if probe is None:
            raise ContentError("Recording checks are unavailable on this hub.")
        result = subprocess.run(
            [probe, "-v", "error", "-protocol_whitelist", "file", "-format_whitelist", choice[0],
             "-select_streams", "a:0", "-show_entries", "stream=codec_name",
             "-of", "default=noprint_wrappers=1:nokey=1", f"file:{source}"],
            check=False, capture_output=True, timeout=20, text=True,
        )
        codec = result.stdout.strip() if result.returncode == 0 else ""
        if not codec:
            raise ContentError(NOT_A_RECORDING)
        if choice[1] and codec not in choice[1]:
            raise ContentError("The recording format does not match its file type.")
        prepared = work / "whisper.wav"
        convert(
            source, prepared, limit_seconds=AUDIO_MS_LIMIT // 1000 + 1,
            timeout=deadline - time.monotonic(),
        )
        duration = _duration_ms(prepared)
        if duration <= 0:
            raise ContentError("The recording is empty.")
        if duration > AUDIO_MS_LIMIT:
            raise ContentError("That recording is longer than 30 minutes.")
        murmur = work / "murmur.wav" if purpose == "whisper" else None
        if murmur is not None:
            convert(
                prepared, murmur, MURMUR_FILTER, limit_seconds=AUDIO_MS_LIMIT // 1000 + 1,
                timeout=deadline - time.monotonic(),
            )
        return prepared, murmur, duration
    except (subprocess.SubprocessError, OSError, EOFError, wave.Error, MurmurError) as error:
        raise ContentError("The upload didn’t finish. Upload the file again.") from error
    finally:
        staging.MEDIA_WORK.release()


def stage_audio(
    db: sqlite3.Connection, root: Path, *, source: IO[bytes], name: str, purpose: str,
    account_id: str, form_key: str, ttl_ms: int, now: Moment,
) -> tuple[str, int]:
    with tempfile.TemporaryDirectory(dir=root) as directory:
        work = Path(directory)
        raw = work / "recording"
        size = 0
        with raw.open("wb") as target:
            for chunk in iter(lambda: source.read(128 * 1024), b""):
                size += len(chunk)
                if size > AUDIO_SIZE_LIMIT:
                    raise ContentError("That recording is larger than 100 MB.")
                target.write(chunk)
        prepared, murmur, duration = prepare_audio(raw, name, work, purpose)
        with mutation(db):
            with prepared.open("rb") as handle:
                staged_id = staging.stage_asset(
                    db,
                    root / "assets",
                    request=staging.StageRequest(
                        account_id=account_id,
                        form_key=form_key,
                        purpose="audio",
                        source=handle,
                        name=name,
                        media_type=AUDIO_MEDIA,
                        limit=AUDIO_SIZE_LIMIT,
                        ttl_ms=ttl_ms,
                        replace=form_key.startswith("object-add:"),
                    ),
                    now=now,
                )
            bed = _store_audio(db, root, murmur, now) if murmur is not None else None
            db.execute(
                "UPDATE staged_asset SET duration_ms=?, murmur_digest=? WHERE id=?",
                (duration, bed, staged_id),
            )
        return staged_id, duration


def _store_audio(db: sqlite3.Connection, root: Path, path: Path, now: Moment) -> str:
    with path.open("rb") as handle:
        digest, size = write_asset(root / "assets", handle, AUDIO_SIZE_LIMIT)
    record_asset(db, digest, size, AUDIO_MEDIA, now.wall_ms)
    return digest


def install_audio(
    db: sqlite3.Connection, root: Path, *, object_id: str, language_id: str, purpose: str,
    source: Path, audio_name: str | None, actor_id: str | None, now: Moment,
) -> int:
    with tempfile.TemporaryDirectory() as directory:
        prepared, murmur, duration = prepare_audio(source, audio_name or source.name,
                                                   Path(directory), purpose)
        with mutation(db):
            digest = _store_audio(db, root, prepared, now)
            bed = _store_audio(db, root, murmur, now) if murmur is not None else None
            _install(
                db, object_id=object_id, language_id=language_id, purpose=purpose,
                audio_digest=digest, murmur_digest=bed, audio_name=audio_name, audio_ms=duration,
                actor_id=actor_id, now=now,
            )
    reclaim_revisions(db, root / "assets")
    return duration


def install_transcript(
    db: sqlite3.Connection,
    root: Path,
    *,
    object_id: str,
    language_id: str,
    purpose: str,
    text: str,
    actor_id: str | None,
    now: Moment,
) -> str:
    raw = text.encode("utf-8")
    if len(raw) > TRANSCRIPT_SIZE_LIMIT:
        raise ContentError("That transcript is larger than 1 MB.")
    with mutation(db):
        digest, size = write_asset(root / "assets", io.BytesIO(raw), TRANSCRIPT_SIZE_LIMIT)
        record_asset(db, digest, size, TEXT_MEDIA, now.wall_ms)
        _install(
            db,
            object_id=object_id,
            language_id=language_id,
            purpose=purpose,
            transcript_digest=digest,
            actor_id=actor_id,
            now=now,
        )
    reclaim_revisions(db, root / "assets")
    return digest


def remove_content(
    db: sqlite3.Connection,
    root: Path,
    *,
    object_id: str,
    language_id: str,
    purpose: str,
    kind: str,
    actor_id: str | None,
    now: Moment,
) -> None:
    row = db.execute(
        "SELECT audio_digest, transcript_digest, audio_name, audio_ms"
        " FROM content_revision"
        " WHERE object_id=? AND language_id=? AND purpose=? AND current=1",
        (object_id, language_id, purpose),
    ).fetchone()
    if row is None:
        raise ContentError("That record is no longer available.")
    kept_audio = None if kind == "audio" else row["audio_digest"]
    kept_transcript = None if kind == "transcript" else row["transcript_digest"]
    if kept_audio is None and kept_transcript is None:
        with mutation(db):
            db.execute(
                "UPDATE content_revision SET current=0"
                " WHERE object_id=? AND language_id=? AND purpose=? AND current=1",
                (object_id, language_id, purpose),
            )
            db.execute("UPDATE installation SET content_epoch=content_epoch+1 WHERE id=1")
            log_activity(db, now.wall_ms, "object_content_removed",
                         {"object": object_id, "language": language_id, "purpose": purpose,
                          "kind": kind}, actor_id=actor_id)
        reclaim_revisions(db, root / "assets")
        return
    if kind == "audio":
        _install(
            db,
            object_id=object_id,
            language_id=language_id,
            purpose=purpose,
            audio_digest=None,
            murmur_digest=None,
            audio_name=None,
            audio_ms=None,
            actor_id=actor_id,
            now=now,
        )
    else:
        _install(
            db,
            object_id=object_id,
            language_id=language_id,
            purpose=purpose,
            transcript_digest=None,
            actor_id=actor_id,
            now=now,
        )
    reclaim_revisions(db, root / "assets")


def install_staged_audio(
    db: sqlite3.Connection,
    root: Path,
    *,
    staged_id: str,
    object_id: str,
    language_id: str,
    purpose: str,
    actor_id: str | None,
    now: Moment,
) -> int:
    row = db.execute(
        "SELECT * FROM staged_asset WHERE id=? AND purpose='audio' AND expires_ms>?",
        (staged_id, now.wall_ms),
    ).fetchone()
    if row is None or row["duration_ms"] is None:
        raise ContentError("That upload expired. Upload it again.")
    with mutation(db):
        _install(
            db, object_id=object_id, language_id=language_id, purpose=purpose,
            audio_digest=row["digest"], murmur_digest=row["murmur_digest"], audio_name=row["name"],
            audio_ms=row["duration_ms"], actor_id=actor_id, now=now,
        )
        staging.discard_staged(db, root / "assets", staged_id)
    reclaim_revisions(db, root / "assets")
    return int(row["duration_ms"])


def language_rows(
    db: sqlite3.Connection, story_id: str | None, purpose: str, object_id: str | None = None
) -> list[sqlite3.Row]:
    return db.execute(
        "SELECT l.id, l.name, l.tag, l.direction, l.published,"
        " r.id AS version, r.audio_name, r.audio_ms,"
        " r.audio_digest IS NOT NULL AS has_audio,"
        " r.transcript_digest IS NOT NULL AS has_transcript"
        " FROM language l"
        " LEFT JOIN content_revision r ON r.object_id=? AND r.language_id=l.id"
        " AND r.purpose=? AND r.current=1"
        " WHERE l.story_id=? AND l.removed_ms IS NULL"
        " ORDER BY l.rowid",
        (object_id or "", purpose, story_id),
    ).fetchall()
