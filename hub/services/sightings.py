import sqlite3
from dataclasses import dataclass

from hub.services.time import Moment

BATTERY_LOW_MV = 2800
BATTERY_VERY_LOW_MV = 2500
BATTERY_MV_LIMIT = 65535


@dataclass(frozen=True)
class Sighting:
    beacon: str
    rssi: int
    mono_ms: int
    battery_mv: int | None = None


def battery_level(millivolts: int) -> str:
    if millivolts < BATTERY_VERY_LOW_MV:
        return "very_low"
    if millivolts < BATTERY_LOW_MV:
        return "low"
    return "ok"


class HubRadio:
    def __init__(self, capacity: int = 1024) -> None:
        if capacity < 1:
            raise ValueError("Radio capacity must be positive")
        self.capacity = capacity
        self.known: dict[str, Sighting] = {}

    def observe(self, sighting: Sighting) -> None:
        if not sighting.beacon or len(sighting.beacon) > 128 or not -127 <= sighting.rssi <= 20:
            raise ValueError("Invalid beacon sighting")
        if sighting.battery_mv is not None and not 0 <= sighting.battery_mv <= BATTERY_MV_LIMIT:
            raise ValueError("Invalid battery value")
        old = self.known.get(sighting.beacon)
        if old is not None and sighting.mono_ms < old.mono_ms:
            return
        self.known.pop(sighting.beacon, None)
        self.known[sighting.beacon] = sighting
        if len(self.known) > self.capacity:
            del self.known[next(iter(self.known))]

    def scan_unregistered(
        self,
        db: sqlite3.Connection,
        now_ms: int,
        window_ms: int,
    ) -> list[Sighting]:
        registered = {row[0] for row in db.execute("SELECT beacon_id FROM token_pairing")}
        fresh = [
            entry
            for key, entry in self.known.items()
            if key not in registered and 0 <= now_ms - entry.mono_ms <= window_ms
        ]
        return sorted(fresh, key=lambda entry: (-entry.rssi, entry.beacon))


def record(
    db: sqlite3.Connection,
    beacon: str,
    rssi: int,
    battery_mv: int | None,
    now: Moment,
) -> None:
    db.execute(
        "INSERT INTO beacon_sighting (beacon_id, rssi, battery_mv, seen_wall_ms, seen_mono_ms)"
        " VALUES (?,?,?,?,?)"
        " ON CONFLICT(beacon_id) DO UPDATE SET rssi=excluded.rssi,"
        " battery_mv=excluded.battery_mv, seen_wall_ms=excluded.seen_wall_ms,"
        " seen_mono_ms=excluded.seen_mono_ms",
        (beacon, rssi, battery_mv, now.wall_ms, now.mono_ms),
    )
