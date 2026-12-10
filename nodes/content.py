import hashlib
import os
from pathlib import Path

CAP_BYTES = 1 << 30
LOW_WATER_BYTES = 768 << 20
DIGEST_BYTES = 32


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

    def store(self, digest: str, data: bytes) -> Path:
        if not self._valid(digest):
            raise ValueError("Invalid content digest")
        if digest_of(data) != digest:
            raise ValueError("Content digest does not match its bytes")
        target = self.root / digest
        temporary = self.root / f".{digest}.part"
        temporary.write_bytes(data)
        os.replace(temporary, target)
        return target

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


def needed(manifest: list[dict[str, object]], language: str | None = None) -> list[str]:
    digests: list[str] = []
    for row in manifest:
        if language is not None and row.get("language_id") != language:
            continue
        for key in ("audio_digest", "murmur_digest"):
            value = row.get(key)
            if isinstance(value, str) and value not in digests:
                digests.append(value)
    return digests
