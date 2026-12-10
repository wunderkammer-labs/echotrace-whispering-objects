import hashlib
import threading
import time
from collections.abc import Iterator
from pathlib import Path

from nodes.content import ContentCache, digest_of
from nodes.fetch import ContentPoller, ContentWorker, sync, wanted


def test_wanted_lists_each_digest_once() -> None:
    manifest: tuple[dict[str, object], ...] = (
        {"audio_digest": "a" * 64, "murmur_digest": "b" * 64},
        {"audio_digest": "a" * 64, "murmur_digest": None},
    )
    assert wanted(manifest) == ["a" * 64, "b" * 64]


def test_sync_fetches_only_missing_content(tmp_path: Path) -> None:
    cache = ContentCache(tmp_path)
    present = b"present"
    digest = digest_of(present)
    cache.store(digest, present)
    fetched: list[str] = []
    fresh = digest_of(b"new")

    def fetch(value: str) -> list[bytes]:
        fetched.append(value)
        if value != fresh:
            raise OSError("not found")
        return [b"n", b"ew"]

    manifest: tuple[dict[str, object], ...] = (
        {"audio_digest": digest, "murmur_digest": fresh},
    )
    verified = sync(cache, manifest, fetch)

    assert fetched == [fresh]
    assert verified == [digest, fresh]
    assert cache.path(fresh) is not None


def test_sync_refuses_bytes_that_do_not_match(tmp_path: Path) -> None:
    cache = ContentCache(tmp_path)
    verified = sync(cache, ({"audio_digest": "d" * 64, "murmur_digest": None},), lambda _: [b"x"])
    assert verified == []
    assert cache.path("d" * 64) is None


def test_sync_survives_an_unreachable_hub(tmp_path: Path) -> None:
    cache = ContentCache(tmp_path)

    def unreachable(_digest: str) -> list[bytes]:
        raise OSError("connection refused")

    assert sync(cache, ({"audio_digest": "e" * 64, "murmur_digest": None},), unreachable) == []
    assert list(tmp_path.iterdir()) == []


def test_the_poller_retries_missing_content_after_the_interval(tmp_path: Path) -> None:
    cache = ContentCache(tmp_path)
    data = b"media"
    digest = digest_of(data)
    attempts: list[int] = []

    def fetch(value: str) -> list[bytes]:
        attempts.append(1)
        if len(attempts) == 1:
            raise OSError("timed out")
        return [data]

    poller = ContentPoller(cache, fetch, interval_ms=1_000)
    manifest: tuple[dict[str, object], ...] = (
        {"audio_digest": digest, "murmur_digest": None},
    )
    assert poller.update(0, manifest, 1) == []
    assert poller.update(500, manifest, 1) == []
    assert poller.update(1_000, manifest, 1) == [digest]
    assert poller.update(1_500, manifest, 1) == [digest]
    assert len(attempts) == 2


def test_the_poller_fetches_again_when_the_epoch_changes(tmp_path: Path) -> None:
    cache = ContentCache(tmp_path)
    digest = digest_of(b"media")
    calls: list[str] = []

    def fetch(value: str) -> list[bytes]:
        calls.append(value)
        return [b"media"]

    poller = ContentPoller(cache, fetch)
    manifest: tuple[dict[str, object], ...] = (
        {"audio_digest": digest, "murmur_digest": None},
    )
    assert poller.update(0, manifest, 1) == [digest]
    assert poller.update(10, manifest, 2) == [digest]
    assert len(calls) == 1


def test_a_download_failing_partway_leaves_nothing_behind(tmp_path: Path) -> None:
    cache = ContentCache(tmp_path)
    digest = digest_of(b"whole file")

    def broken(_digest: str) -> Iterator[bytes]:
        yield b"whole"
        raise OSError("connection reset")

    assert sync(cache, ({"audio_digest": digest, "murmur_digest": None},), broken) == []
    assert list(tmp_path.iterdir()) == []


def test_a_large_file_is_written_in_pieces_without_a_size_cap(tmp_path: Path) -> None:
    cache = ContentCache(tmp_path)
    piece = bytes(range(256)) * 4096
    pieces = 24
    digest = hashlib.sha256(piece * pieces).hexdigest()
    served: list[int] = []

    def fetch(_digest: str) -> Iterator[bytes]:
        for index in range(pieces):
            served.append(index)
            yield piece

    assert sync(cache, ({"audio_digest": digest, "murmur_digest": None},), fetch) == [digest]
    path = cache.path(digest)
    assert path is not None and path.stat().st_size == len(piece) * pieces
    assert len(served) == pieces


def test_the_worker_downloads_off_the_decision_loop(tmp_path: Path) -> None:
    cache = ContentCache(tmp_path)
    data = b"media"
    digest = digest_of(data)
    release = threading.Event()

    def slow(_digest: str) -> Iterator[bytes]:
        release.wait(5)
        yield data

    worker = ContentWorker(ContentPoller(cache, slow))
    worker.start()
    manifest: tuple[dict[str, object], ...] = ({"audio_digest": digest, "murmur_digest": None},)
    started = time.monotonic()
    worker.want(manifest, 1)
    assert time.monotonic() - started < 0.1
    assert worker.verified == []
    release.set()
    deadline = time.monotonic() + 5
    while worker.verified != [digest] and time.monotonic() < deadline:
        time.sleep(0.01)
    worker.stop()
    assert worker.verified == [digest]
