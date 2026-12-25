import hashlib
import os
from collections.abc import Iterable
from pathlib import Path

from shared.incidents import record

CAP_BYTES = 1 << 30
LOW_WATER_BYTES = 768 << 20
DIGEST_BYTES = 32
CHUNK_BYTES = 64 << 10


def digest_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class ContentCache:
    def __init__(
        self,
        root: Path,
        cap_bytes: int = CAP_BYTES,
        low_water_bytes: int = LOW_WATER_BYTES,
    ) -> None:
        self.root = root
        self.cap_bytes = cap_bytes
        self.low_water_bytes = low_water_bytes
        self.root.mkdir(parents=True, exist_ok=True)
        self.checked: set[str] = set()
        self.damaged: set[str] = set()
        self.replaced: set[str] = set()

    def store(self, digest: str, data: bytes) -> Path:
        return self.receive(digest, [data])

    def receive(self, digest: str, chunks: Iterable[bytes]) -> Path:
        if not self._valid(digest):
            raise ValueError("Invalid content digest")
        target = self.root / digest
        temporary = self.root / f".{digest}.part"
        checksum = hashlib.sha256()
        try:
            with temporary.open("wb") as staged:
                for chunk in chunks:
                    checksum.update(chunk)
                    staged.write(chunk)
            if checksum.hexdigest() != digest:
                raise ValueError("Content digest does not match its bytes")
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
        self.checked.add(digest)
        if digest in self.damaged:
            self.damaged.discard(digest)
            self.replaced.add(digest)
        return target

    def holds(self, digest: str) -> bool:
        return digest not in self.damaged and self.path(digest) is not None

    def doubt(self, digest: str) -> None:
        self.checked.discard(digest)

    def check_one(self, digests: Iterable[str]) -> None:
        for digest in digests:
            if digest not in self.checked and self.holds(digest):
                self._check(digest)
                return

    def _check(self, digest: str) -> None:
        self.checked.add(digest)
        checksum = hashlib.sha256()
        error: OSError | None = None
        try:
            with (self.root / digest).open("rb") as stored:
                while chunk := stored.read(CHUNK_BYTES):
                    checksum.update(chunk)
        except FileNotFoundError:
            self.checked.discard(digest)
            return
        except OSError as failure:
            error = failure
        if error is not None or checksum.hexdigest() != digest:
            self.damaged.add(digest)
            record("content", "file_damaged", "failed", error=error, digest=digest)

    def path(self, digest: str) -> Path | None:
        candidate = self.root / digest
        if not self._valid(digest) or not candidate.is_file():
            return None
        os.utime(candidate)
        return candidate

    def size(self) -> int:
        return sum(entry.stat().st_size for entry in self.root.iterdir() if entry.is_file())

    def evict(self, keep: set[str] | None = None) -> None:
        protected = keep or set()
        entries = sorted(
            (
                entry
                for entry in self.root.iterdir()
                if entry.is_file() and not entry.name.startswith(".")
            ),
            key=lambda entry: entry.stat().st_mtime,
        )
        total = self.size()
        for entry in entries:
            if total <= self.low_water_bytes:
                return
            if entry.name in protected:
                continue
            total -= entry.stat().st_size
            entry.unlink()

    def _valid(self, digest: str) -> bool:
        return len(digest) == DIGEST_BYTES * 2 and all(
            character in "0123456789abcdef" for character in digest
        )
