import time
from dataclasses import dataclass
from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

MINUTE_MS = 60_000
HOUR_MS = 60 * MINUTE_MS
DAY_MS = 24 * HOUR_MS


def local_moment(ms: int, timezone: str) -> datetime:
    return datetime.fromtimestamp(ms / 1000, ZoneInfo(timezone))


@dataclass(frozen=True)
class Moment:
    wall_ms: int
    mono_ms: int
    boot: str
    confirmed: bool

    def elapsed(self, earlier: "Moment") -> int | None:
        if self.boot == earlier.boot:
            interval = self.mono_ms - earlier.mono_ms
        elif self.confirmed and earlier.confirmed:
            interval = self.wall_ms - earlier.wall_ms
        else:
            return None
        return interval if interval >= 0 else None

    def local(self, timezone: str) -> tuple[str, int, int]:
        local = local_moment(self.wall_ms, timezone)
        offset = local.utcoffset()
        return (
            local.date().isoformat(),
            local.hour,
            int(offset.total_seconds() // 60) if offset else 0,
        )


class HubClock:
    def __init__(self) -> None:
        self.boot = str(uuid4())

    def now(self, confirmed: bool) -> Moment:
        return Moment(
            time.time_ns() // 1_000_000, time.monotonic_ns() // 1_000_000, self.boot, confirmed
        )
