import os
from pathlib import Path

import pytest

from nodes.content import ContentCache, digest_of, needed


def test_stored_content_is_found_by_its_digest(tmp_path: Path) -> None:
    cache = ContentCache(tmp_path)
    data = b"whisper"
    digest = digest_of(data)
    path = cache.store(digest, data)
    assert path.read_bytes() == data
    assert cache.path(digest) == path


def test_mismatched_or_malformed_digests_are_refused(tmp_path: Path) -> None:
    cache = ContentCache(tmp_path)
    with pytest.raises(ValueError, match="Invalid content digest"):
        cache.store("not-a-digest", b"x")
    with pytest.raises(ValueError, match="does not match"):
        cache.store(digest_of(b"other"), b"x")


def test_eviction_drops_the_least_recently_used_first(tmp_path: Path) -> None:
    cache = ContentCache(tmp_path, cap_bytes=300, low_water_bytes=200)
    old = cache.store(digest_of(b"a" * 100), b"a" * 100)
    middle = cache.store(digest_of(b"b" * 100), b"b" * 100)
    new = cache.store(digest_of(b"c" * 100), b"c" * 100)
    os.utime(old, (1000, 1000))
    os.utime(middle, (2000, 2000))
    os.utime(new, (3000, 3000))
    cache.evict()
    assert not old.exists()
    assert middle.exists()
    assert new.exists()
    assert cache.size() <= 200


def test_content_in_use_is_never_evicted(tmp_path: Path) -> None:
    cache = ContentCache(tmp_path, cap_bytes=300, low_water_bytes=100)
    kept = digest_of(b"a" * 100)
    cache.store(kept, b"a" * 100)
    cache.store(digest_of(b"b" * 100), b"b" * 100)
    cache.evict(keep={kept})
    assert cache.path(kept) is not None
    assert cache.size() == 100


def test_the_manifest_names_what_a_language_needs() -> None:
    manifest: list[dict[str, object]] = [
        {"language_id": "en", "audio_digest": "a" * 64, "murmur_digest": "b" * 64},
        {"language_id": "fr", "audio_digest": "c" * 64, "murmur_digest": None},
    ]
    assert needed(manifest, "en") == ["a" * 64, "b" * 64]
    assert needed(manifest) == ["a" * 64, "b" * 64, "c" * 64]
