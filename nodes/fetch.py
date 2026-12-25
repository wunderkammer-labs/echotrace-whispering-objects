import ssl
import time
import urllib.request
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from threading import Event, Thread

from nodes.content import ContentCache
from shared.incidents import record

TIMEOUT_S = 10
CHUNK_BYTES = 64 << 10
WORKER_MS = 1000

Fetch = Callable[[str], Iterable[bytes]]
Manifest = tuple[dict[str, object], ...]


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

    def __call__(self, digest: str) -> Iterator[bytes]:
        request = urllib.request.Request(f"{self.base_url}/node/v1/content/{digest}")
        with urllib.request.urlopen(request, context=self.context, timeout=TIMEOUT_S) as reply:
            while chunk := reply.read(CHUNK_BYTES):
                yield chunk


def wanted(manifest: Manifest) -> list[str]:
    digests: list[str] = []
    for row in manifest:
        for key in ("audio_digest", "murmur_digest"):
            value = row.get(key)
            if isinstance(value, str) and value not in digests:
                digests.append(value)
    return digests


def sync(cache: ContentCache, manifest: Manifest, fetch: Fetch) -> list[str]:
    verified: list[str] = []
    for digest in wanted(manifest):
        if cache.holds(digest):
            verified.append(digest)
            continue
        try:
            cache.receive(digest, fetch(digest))
        except (OSError, ValueError) as error:
            record("content", "download", "failed", error=error, repeats=True, digest=digest)
            continue
        record("content", "download", "ok", digest=digest)
        verified.append(digest)
    return verified


class ContentPoller:
    def __init__(
        self,
        cache: ContentCache,
        fetch: Fetch,
        interval_ms: int = 60_000,
    ) -> None:
        self.cache = cache
        self.fetch = fetch
        self.interval_ms = interval_ms
        self.epoch: object = None
        self.next_ms = 0

    def update(self, now_ms: int, manifest: Manifest, epoch: object) -> list[str]:
        digests = wanted(manifest)
        self.cache.check_one(digests)
        missing = [digest for digest in digests if not self.cache.holds(digest)]
        changed = epoch != self.epoch
        due = missing and now_ms >= self.next_ms
        if not changed and not due:
            return [digest for digest in digests if digest not in missing]
        self.epoch = epoch
        self.next_ms = now_ms + self.interval_ms
        return sync(self.cache, manifest, self.fetch)


class ContentWorker:
    def __init__(self, poller: ContentPoller) -> None:
        self.poller = poller
        self.requests: deque[tuple[Manifest, object]] = deque(maxlen=1)
        self.latest: tuple[Manifest, object] | None = None
        self.verified: list[str] = []
        self.stop_event = Event()
        self.thread: Thread | None = None

    def want(self, manifest: Manifest, epoch: object) -> None:
        self.requests.append((manifest, epoch))

    def step(self, now_ms: int) -> None:
        while self.requests:
            self.latest = self.requests.popleft()
        if self.latest is not None:
            self.verified = self.poller.update(now_ms, *self.latest)

    def start(self) -> None:
        self.thread = Thread(target=self._run, name="fetch", daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        if self.thread is not None:
            self.thread.join(timeout=2)

    def _run(self) -> None:
        while not self.stop_event.is_set():
            self.step(time.monotonic_ns() // 1_000_000)
            self.stop_event.wait(WORKER_MS / 1000)
