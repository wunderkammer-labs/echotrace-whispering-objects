from dataclasses import dataclass, field
from uuid import uuid4

from nodes.zones import LEAN_IN, LISTEN, NOTICE, Presence, ZoneSettings

HEARD_SHARE = 0.6
LEAVE_HYSTERESIS_DB = 3.0


@dataclass(frozen=True)
class Visit:
    token: str
    journey: str
    generation: int
    language: str


@dataclass(frozen=True)
class Clip:
    duration_ms: int
    content_version: str


@dataclass
class Listener:
    visit: Visit
    started_ms: int
    above_ms: int = 0
    credited: bool = False
    left: bool = False


@dataclass
class Playback:
    playback_id: str
    language: str
    version: str
    started_ms: int
    duration_ms: int
    listeners: dict[str, Listener] = field(default_factory=dict)

    @property
    def ends_ms(self) -> int:
        return self.started_ms + self.duration_ms


@dataclass
class Pending:
    visit: Visit


@dataclass
class Event:
    kind: str
    token: str
    journey: str
    generation: int
    language: str
    playback: str
    version: str
    share: float = 0.0


class PlaybackEngine:
    def __init__(self, settings: ZoneSettings, heard_share: float = HEARD_SHARE) -> None:
        self.settings = settings
        self.heard_share = heard_share
        self.current: Playback | None = None
        self.ended: tuple[Playback, str] | None = None
        self.pending: list[Pending] = []
        self.heard: dict[tuple[str, str], bool] = {}
        self.served: dict[tuple[str, str], bool] = {}
        self.noticed: dict[tuple[str, str], str] = {}
        self.live: set[tuple[str, str]] = set()
        self.waited: set[tuple[str, str]] = set()
        self.light = "off"
        self.last_tick: int | None = None

    def update(
        self,
        now_ms: int,
        zone: str,
        presence: Presence,
        visits: dict[str, Visit],
        clips: dict[str, Clip],
        permitted: bool,
        light_on: bool = True,
        may_start: bool | None = None,
    ) -> list[Event]:
        events: list[Event] = []
        self.ended = None
        self._observe(now_ms, zone, presence, visits, events)
        if self.current is not None and not permitted:
            self._finish("permission_lost", served=False)
        if self.current is not None and all(
            self._away(zone, presence, listener.visit.token, now_ms)
            for listener in self.current.listeners.values()
        ):
            self._finish("listeners_left", served=False)
        if self.current is not None:
            self._credit(now_ms, zone, presence, events)
            if now_ms >= self.current.ends_ms:
                self._finish("finished")
        if self.current is None and (permitted if may_start is None else may_start):
            self._start(now_ms, clips, events)
        self.last_tick = now_ms
        self._light(zone, presence, now_ms, light_on and permitted)
        return events

    def _observe(
        self,
        now_ms: int,
        zone: str,
        presence: Presence,
        visits: dict[str, Visit],
        events: list[Event],
    ) -> None:
        tracked = presence.tracked(now_ms)
        self.live = set()
        for token, visit in visits.items():
            key = (token, visit.journey)
            self.live.add(key)
            if token not in tracked:
                self.heard[key] = False
                self.served[key] = False
                continue
            level = presence.level_of(token, now_ms)
            if level is None or level < self.settings.notice_level:
                continue
            if self.noticed.get(key) != visit.language:
                self.noticed[key] = visit.language
                events.append(
                    Event("notice", token, visit.journey, visit.generation, visit.language, "", "")
                )
            if not self.listening(zone, presence, token, now_ms):
                if self._away(zone, presence, token, now_ms):
                    self.heard[key] = False
                    self.served[key] = False
                    self._depart(token)
                continue
            if self._queued(token):
                continue
            if self.served.get(key):
                continue
            self.pending.append(Pending(visit))
            self._late(visit, events)
        for store in (self.heard, self.served, self.noticed):
            for key in [key for key in store if key not in self.live]:
                del store[key]
        self.pending = [
            pending
            for pending in self.pending
            if self.listening(zone, presence, pending.visit.token, now_ms)
        ]

    def _depart(self, token: str) -> None:
        if self.current is not None and token in self.current.listeners:
            self.current.listeners[token].left = True

    def _late(self, visit: Visit, events: list[Event]) -> None:
        current = self.current
        if current is None or visit.token in current.listeners:
            return
        key = (current.playback_id, visit.journey)
        if key in self.waited:
            return
        self.waited.add(key)
        events.append(
            Event(
                "playback.late_arrival",
                visit.token,
                visit.journey,
                visit.generation,
                current.language,
                current.playback_id,
                current.version,
            )
        )

    def _start(self, now_ms: int, clips: dict[str, Clip], events: list[Event]) -> None:
        while self.pending:
            trigger = self.pending.pop(0)
            clip = clips.get(trigger.visit.language)
            if clip is None:
                continue
            same = [trigger]
            rest: list[Pending] = []
            for pending in self.pending:
                if pending.visit.language == trigger.visit.language:
                    same.append(pending)
                else:
                    rest.append(pending)
            self.pending = rest
            playback_id = str(uuid4())
            listeners: dict[str, Listener] = {}
            for pending in same:
                listeners[pending.visit.token] = Listener(pending.visit, now_ms)
                events.append(
                    Event(
                        "playback.started",
                        pending.visit.token,
                        pending.visit.journey,
                        pending.visit.generation,
                        trigger.visit.language,
                        playback_id,
                        clip.content_version,
                    )
                )
            self.current = Playback(
                playback_id,
                trigger.visit.language,
                clip.content_version,
                now_ms,
                clip.duration_ms,
                listeners,
            )
            return

    def _credit(
        self, now_ms: int, zone: str, presence: Presence, events: list[Event]
    ) -> None:
        assert self.current is not None
        total = max(1, self.current.duration_ms)
        step = 0 if self.last_tick is None else now_ms - self.last_tick
        for listener in self.current.listeners.values():
            level = presence.fresh_level(listener.visit.token, now_ms)
            if zone == LISTEN and level is not None and level >= self.settings.listen_level:
                listener.above_ms += step
            if listener.credited:
                continue
            if listener.above_ms / total >= self.heard_share:
                listener.credited = True
                self.heard[(listener.visit.token, listener.visit.journey)] = True
                events.append(
                    Event(
                        "whisper.heard",
                        listener.visit.token,
                        listener.visit.journey,
                        listener.visit.generation,
                        self.current.language,
                        self.current.playback_id,
                        self.current.version,
                        share=round(listener.above_ms / total, 3),
                    )
                )

    def _finish(self, reason: str, served: bool = True) -> None:
        assert self.current is not None
        self.ended = (self.current, reason)
        if served:
            for listener in self.current.listeners.values():
                if not listener.left:
                    self.served[(listener.visit.token, listener.visit.journey)] = True
        self.waited = {key for key in self.waited if key[0] != self.current.playback_id}
        self.current = None

    def listening(self, zone: str, presence: Presence, token: str, now_ms: int) -> bool:
        if zone != LISTEN:
            return False
        level = presence.level_of(token, now_ms)
        return level is not None and level >= self.settings.listen_level

    def _away(self, zone: str, presence: Presence, token: str, now_ms: int) -> bool:
        if zone != LISTEN:
            return True
        level = presence.level_of(token, now_ms)
        return level is None or level < self.settings.listen_level - LEAVE_HYSTERESIS_DB

    def _queued(self, token: str) -> bool:
        listener = None if self.current is None else self.current.listeners.get(token)
        if listener is not None and not listener.left:
            return True
        return any(pending.visit.token == token for pending in self.pending)

    def _light(self, zone: str, presence: Presence, now_ms: int, light_on: bool) -> None:
        if not light_on:
            self.light = "off"
        elif any(
            self.heard.get((token, journey))
            and token in presence.tracked(now_ms)
            and (presence.level_of(token, now_ms) or -1000) >= self.settings.listen_level
            for token, journey in self.heard
        ):
            self.light = "heard"
        elif self.current is not None:
            self.light = "playing"
        elif zone in {NOTICE, LEAN_IN}:
            self.light = "murmur"
        else:
            self.light = "off"
