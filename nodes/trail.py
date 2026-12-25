from collections.abc import Mapping
from uuid import uuid4

from nodes.playback import Playback, Visit
from shared.incidents import record

STRANGER_GONE_MS = 600_000
STRANGER_LIMIT = 256


class Trail:
    def __init__(self) -> None:
        self.following: dict[str, tuple[str, str]] = {}
        self.refusals: dict[str, str] = {}
        self.strangers: dict[str, int] = {}
        self.zone = "silent"

    def attempt(self, token: str) -> str:
        return self.following.get(token, ("", ""))[1]

    def follow(self, levels: Mapping[str, float], visits: Mapping[str, Visit]) -> None:
        for token, (journey, attempt) in list(self.following.items()):
            visit = visits.get(token)
            if token in levels and visit is not None and visit.journey == journey:
                continue
            del self.following[token]
            self.refusals.pop(token, None)
            record(
                "sensing", "token_gone", "ok", attempt=attempt, token=token, journey=journey,
                reason="not_seen" if visit is not None and visit.journey == journey
                else "visit_not_current",
            )
        for token, level in levels.items():
            visit = visits.get(token)
            if visit is None or token in self.following:
                continue
            attempt = str(uuid4())
            self.following[token] = (visit.journey, attempt)
            record(
                "sensing", "token_detected", "ok", attempt=attempt, token=token,
                journey=visit.journey, language=visit.language, strength=round(level, 1),
            )

    def moved(self, zone: str, distance: float | None, strongest: float | None) -> None:
        if zone != self.zone:
            before, self.zone = self.zone, zone
            record(
                "sensing", "zone_changed", "ok", zone=zone, before=before, distance_mm=distance,
                strength=None if strongest is None else round(strongest, 1),
            )

    def refused(
        self, token: str, reason: str, attempt: str = "", event: str = "playback_refused",
        **context: object,
    ) -> None:
        if not reason:
            self.refusals.pop(token, None)
        elif self.refusals.get(token) != reason:
            self.refusals[token] = reason
            record(
                "playback", event, "refused", reason=reason,
                attempt=attempt or self.attempt(token), token=token, more=context,
            )

    def chosen(self, playback: Playback) -> None:
        for listener in playback.listeners.values():
            record(
                "playback", "playback_chosen", "ok", attempt=self.attempt(listener.visit.token),
                token=listener.visit.token, journey=listener.visit.journey,
                playback=playback.playback_id, language=playback.language,
                version=playback.version, duration_ms=playback.duration_ms,
            )

    def ended(self, playback: Playback, reason: str) -> None:
        for listener in playback.listeners.values():
            record(
                "playback", "playback_ended", "ok", reason=reason,
                attempt=self.attempt(listener.visit.token), token=listener.visit.token,
                journey=listener.visit.journey, playback=playback.playback_id,
                heard=listener.credited, near_ms=listener.above_ms,
            )

    def stranger(self, token: str, rssi: float, now_ms: int) -> None:
        last = self.strangers.pop(token, None)
        self.strangers[token] = now_ms
        while len(self.strangers) > STRANGER_LIMIT:
            del self.strangers[next(iter(self.strangers))]
        if last is None or now_ms - last > STRANGER_GONE_MS:
            record(
                "sensing", "beacon_ignored", "refused", level="Information",
                reason="visit_not_current", token=token, rssi=rssi,
            )
