import ssl
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from nodes.content import ContentCache

TIMEOUT_S = 10
MAX_BYTES = 16 << 20


class Fetch(Protocol):
    def __call__(self, digest: str) -> bytes | None: ...


class MediaFetch:
    def __init__(
        self,
        base_url: str,
        ca: Path,
        certificate: Path,
        key: Path,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.context = ssl.create_default_context(cafile=str(ca))
        self.context.load_cert_chain(str(certificate), str(key))

    def __call__(self, digest: str) -> bytes | None:
        request = urllib.request.Request(f"{self.base_url}/node/v1/content/{digest}")
        try:
            with urllib.request.urlopen(request, context=self.context, timeout=TIMEOUT_S) as reply:
                data: bytes = reply.read(MAX_BYTES + 1)
        except (urllib.error.URLError, OSError):
            return None
        if len(data) > MAX_BYTES:
            return None
        return data


def wanted(manifest: tuple[dict[str, object], ...]) -> list[str]:
    digests: list[str] = []
    for row in manifest:
        for key in ("audio_digest", "murmur_digest"):
            value = row.get(key)
            if isinstance(value, str) and value not in digests:
                digests.append(value)
    return digests


def sync(
    cache: ContentCache,
    manifest: tuple[dict[str, object], ...],
    fetch: Callable[[str], bytes | None],
) -> list[str]:
    verified: list[str] = []
    for digest in wanted(manifest):
        if cache.path(digest) is not None:
            verified.append(digest)
            continue
        data = fetch(digest)
        if data is None:
            continue
        try:
            cache.store(digest, data)
        except ValueError:
            continue
        verified.append(digest)
    return verified
