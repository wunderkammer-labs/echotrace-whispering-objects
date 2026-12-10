from pathlib import Path

from nodes.content import ContentCache, digest_of
from nodes.fetch import sync, wanted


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
