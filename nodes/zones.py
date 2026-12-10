from collections import deque
from dataclasses import dataclass, replace
from math import log10

SILENT = "silent"
NOTICE = "notice"
LEAN_IN = "lean_in"
LISTEN = "listen"
ORDER = (SILENT, NOTICE, LEAN_IN, LISTEN)

EDGE_BUFFER_MM = 200
LISTEN_ENTER_MS = 1500
EXIT_MS = 2000
NOTICE_EXIT_MS = 3000
UNSEEN_MS = 3000
FRESH_MS = 1000
MEDIAN_SAMPLES = 3
ALPHA = 0.4
REFERENCE_DBM = -59.0
SLOPE = 30.0
BODY_LOSS_DB = 12.0
LEVEL_FLOOR = -100.0
LEVEL_CEILING = -45.0
FAR_READING_MM = 5000


def level_at(
    distance_mm: float, reference_dbm: float = REFERENCE_DBM, body_loss_db: float = BODY_LOSS_DB
) -> float:
    metres = max(float(distance_mm), 1.0) / 1000.0
    raw = reference_dbm - SLOPE * log10(metres) - body_loss_db
    return max(LEVEL_FLOOR, min(LEVEL_CEILING, raw))


@dataclass(frozen=True)
class ZoneSettings:
    notice_mm: int = 3000
    lean_mm: int = 1200
    listen_mm: int = 700
    reference_dbm: float = REFERENCE_DBM
    body_loss_db: float = BODY_LOSS_DB

    def __post_init__(self) -> None:
        if not 0 < self.listen_mm < self.lean_mm < self.notice_mm:
            raise ValueError("Zone distances must descend from Notice to Listen")
        if not -100 <= self.reference_dbm <= -20 or not 0 <= self.body_loss_db <= 40:
            raise ValueError("Signal constants are outside their plausible range")

    @classmethod
    def from_deployment(cls, signal: dict[str, object]) -> "ZoneSettings":
        return cls(
            reference_dbm=_decibels(signal.get("reference_dbm"), REFERENCE_DBM),
            body_loss_db=_decibels(signal.get("body_loss_db"), BODY_LOSS_DB),
        )

    def from_sync(self, settings: dict[str, object] | None) -> "ZoneSettings":
        if settings is None:
            return replace(self, notice_mm=3000, lean_mm=1200, listen_mm=700)
        return replace(
            self,
            notice_mm=_millimetres(settings.get("notice_mm"), 3000),
            lean_mm=_millimetres(settings.get("lean_mm"), 1200),
            listen_mm=_millimetres(settings.get("listen_mm"), 700),
        )

    def level(self, distance_mm: float) -> float:
        return level_at(distance_mm, self.reference_dbm, self.body_loss_db)

    @property
    def listen_level(self) -> float:
        return self.level(self.listen_mm)

    @property
    def lean_in_level(self) -> float:
        return self.level(self.lean_mm)

    @property
    def notice_level(self) -> float:
        return self.level(self.notice_mm)


def _millimetres(value: object, fallback: int) -> int:
    if value is None:
        return fallback
    if type(value) is not int or value <= 0:
        raise ValueError("Invalid zone distance")
    return value


def _decibels(value: object, fallback: float) -> float:
    if value is None:
        return fallback
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Invalid signal constant")
    return float(value)


@dataclass
class Beacon:
    level: float
    last_seen_ms: int


class Presence:
    def __init__(self) -> None:
        self.beacons: dict[str, Beacon] = {}

    def seen(self, token: str, rssi: float, now_ms: int) -> None:
        current = self.beacons.get(token)
        level = float(rssi) if current is None else ALPHA * rssi + (1 - ALPHA) * current.level
        self.beacons[token] = Beacon(level, now_ms)

    def keep(self, tokens: set[str]) -> None:
        self.beacons = {
            token: beacon for token, beacon in self.beacons.items() if token in tokens
        }

    def tracked(self, now_ms: int) -> dict[str, Beacon]:
        live = {
            token: beacon
            for token, beacon in self.beacons.items()
            if now_ms - beacon.last_seen_ms < UNSEEN_MS
        }
        self.beacons = live
        return live

    def level_of(self, token: str, now_ms: int) -> float | None:
        beacon = self.tracked(now_ms).get(token)
        return None if beacon is None else beacon.level

    def fresh_level(self, token: str, now_ms: int) -> float | None:
        beacon = self.tracked(now_ms).get(token)
        if beacon is None or now_ms - beacon.last_seen_ms > FRESH_MS:
            return None
        return beacon.level

    def above(self, level: float, now_ms: int) -> list[str]:
        return [
            token for token, beacon in self.tracked(now_ms).items() if beacon.level >= level
        ]

    def strongest(self, now_ms: int) -> float | None:
        live = self.tracked(now_ms)
        return max((beacon.level for beacon in live.values()), default=None)


class ZoneModel:
    def __init__(self, settings: ZoneSettings, presence: Presence) -> None:
        self.settings = settings
        self.presence = presence
        self.distances: deque[float] = deque(maxlen=MEDIAN_SAMPLES)
        self.zone = SILENT
        self.enter_since: int | None = None
        self.exit_since: int | None = None
        self.held_since: int | None = None

    def reading(self, distance_mm: float, now_ms: int) -> None:
        self.distances.append(float(distance_mm))

    def distance(self) -> float | None:
        if not self.distances:
            return None
        ordered = sorted(self.distances)
        return ordered[len(ordered) // 2]

    def update(self, now_ms: int) -> str:
        distance = self.distance()
        strongest = self.presence.strongest(now_ms)
        settings = self.settings

        if self.zone == LISTEN:
            keeps = (
                distance is not None
                and distance < settings.listen_mm + EDGE_BUFFER_MM
                and strongest is not None
                and strongest >= settings.listen_level
            )
            if keeps:
                self.exit_since = None
                self.held_since = now_ms
                return self.zone
            if self._exit_elapsed(now_ms, EXIT_MS):
                self.zone = self._lower_zone(distance, strongest)
                self.enter_since = None
                self.exit_since = None
                self.held_since = now_ms
            return self.zone

        if self.zone == LEAN_IN:
            keeps = (
                distance is not None
                and distance < settings.lean_mm + EDGE_BUFFER_MM
                and strongest is not None
                and strongest >= settings.lean_in_level
            )
            if keeps:
                self.exit_since = None
                self.held_since = now_ms
                if self._listen_ready(distance, strongest, now_ms):
                    return self.zone
                return self.zone
            if self._exit_elapsed(now_ms, EXIT_MS):
                self.zone = self._lower_zone(distance, strongest)
                self.enter_since = None
                self.exit_since = None
                self.held_since = now_ms
            return self.zone

        if self.zone == NOTICE:
            if self._listen_ready(distance, strongest, now_ms):
                return self.zone
            if self._lean_ready(distance, strongest):
                self.zone = LEAN_IN
                self.held_since = now_ms
                self.exit_since = None
                return self.zone
            if strongest is not None and strongest >= settings.notice_level:
                self.exit_since = None
                return self.zone
            if self._exit_elapsed(now_ms, NOTICE_EXIT_MS):
                self.zone = SILENT
                self.held_since = now_ms
            return self.zone

        self.held_since = None
        if self._listen_ready(distance, strongest, now_ms):
            return self.zone
        if self._lean_ready(distance, strongest):
            self.zone = LEAN_IN
            self.held_since = now_ms
            return self.zone
        if strongest is not None and strongest >= settings.notice_level:
            self.zone = NOTICE
            self.held_since = now_ms
        return self.zone

    def _listen_ready(self, distance: float | None, strongest: float | None, now_ms: int) -> bool:
        settings = self.settings
        agrees = (
            distance is not None
            and distance < settings.listen_mm
            and strongest is not None
            and strongest >= settings.listen_level
        )
        if not agrees:
            self.enter_since = None
            return False
        if self.enter_since is None:
            self.enter_since = now_ms
        if now_ms - self.enter_since < LISTEN_ENTER_MS:
            return False
        self.zone = LISTEN
        self.enter_since = None
        self.exit_since = None
        self.held_since = now_ms
        return True

    def _lean_ready(self, distance: float | None, strongest: float | None) -> bool:
        return (
            distance is not None
            and distance < self.settings.lean_mm
            and strongest is not None
            and strongest >= self.settings.lean_in_level
        )

    def _lower_zone(self, distance: float | None, strongest: float | None) -> str:
        if self._lean_ready(distance, strongest):
            return LEAN_IN
        if strongest is not None and strongest >= self.settings.notice_level:
            return NOTICE
        return SILENT

    def _exit_elapsed(self, now_ms: int, window_ms: int) -> bool:
        if self.exit_since is None:
            self.exit_since = now_ms
            return False
        return now_ms - self.exit_since >= window_ms
