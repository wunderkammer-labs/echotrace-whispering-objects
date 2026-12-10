from pathlib import Path

from nodes.content import ContentCache, digest_of
from nodes.fetch import ContentPoller, sync, wanted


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

    def fetch(value: str) -> bytes | None:
        fetched.append(value)
        return b"new" if value == fresh else None

    manifest: tuple[dict[str, object], ...] = (
        {"audio_digest": digest, "murmur_digest": fresh},
    )
    verified = sync(cache, manifest, fetch)

    assert fetched == [fresh]
    assert verified == [digest, fresh]
    assert cache.path(fresh) is not None


def test_sync_refuses_bytes_that_do_not_match(tmp_path: Path) -> None:
    cache = ContentCache(tmp_path)
    verified = sync(cache, ({"audio_digest": "d" * 64, "murmur_digest": None},), lambda _: b"x")
    assert verified == []
    assert cache.path("d" * 64) is None


def test_sync_survives_an_unreachable_hub(tmp_path: Path) -> None:
    cache = ContentCache(tmp_path)
    assert sync(cache, ({"audio_digest": "e" * 64, "murmur_digest": None},), lambda _: None) == []


def test_the_poller_retries_missing_content_after_the_interval(tmp_path: Path) -> None:
    cache = ContentCache(tmp_path)
    data = b"media"
    digest = digest_of(data)
    attempts: list[int] = []

    def fetch(value: str) -> bytes | None:
        attempts.append(1)
        return None if len(attempts) == 1 else data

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

    def fetch(value: str) -> bytes | None:
        calls.append(value)
        return b"media"

    poller = ContentPoller(cache, fetch)
    manifest: tuple[dict[str, object], ...] = (
        {"audio_digest": digest, "murmur_digest": None},
    )
    assert poller.update(0, manifest, 1) == [digest]
    assert poller.update(10, manifest, 2) == [digest]
    assert len(calls) == 1
