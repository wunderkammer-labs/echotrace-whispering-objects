import wave
from typing import Protocol

from nodes.audio import Clip as AudioClip
from nodes.audio import Mixer
from nodes.content import ContentCache
from nodes.light import Light
from nodes.playback import Clip as PlaybackClip
from nodes.playback import Event, PlaybackEngine, Visit
from nodes.sense import Sample
from nodes.zones import LEAN_IN, NOTICE, Presence, ZoneModel, ZoneSettings

STOP_FADE_MS = 1500
NOTICE_MURMUR_GAIN = 0.35
LEAN_IN_MURMUR_GAIN = 0.7
STOP_MARGIN_MS = STOP_FADE_MS + 100


class Endpoint(Protocol):
    object_id: str | None
    story: str | None
    epochs: dict[str, int]
    visits: dict[str, dict[str, object]]
    manifest: tuple[dict[str, object], ...]
    settings: dict[str, object] | None

    def queue_event(
        self, kind: str, scope: dict[str, object], body: dict[str, object], now_ms: int
    ) -> None: ...

    def may_continue(self, journey: str, now_ms: int) -> bool: ...

    def may_start(self, journey: str, now_ms: int) -> bool: ...


class Runtime:
    def __init__(
        self,
        endpoint: Endpoint,
        settings: ZoneSettings,
        mixer: Mixer,
        light: Light,
        cache: ContentCache,
        heard_share: float = 0.6,
    ) -> None:
        self.endpoint = endpoint
        self.mixer = mixer
        self.light = light
        self.cache = cache
        self.settings = settings
        self.presence = Presence()
        self.zones = ZoneModel(settings, self.presence)
        self.engine = PlaybackEngine(settings, heard_share)
        self.clips: dict[str, PlaybackClip] = {}
        self.audio: dict[str, AudioClip] = {}
        self.murmurs: dict[str, AudioClip] = {}
        self.signature: tuple[tuple[object, ...], ...] = ()
        self.in_use: set[str] = set()
        self.murmuring = False

    def apply(self, settings: dict[str, object] | None) -> None:
        try:
            zone_settings = self.settings.from_sync(settings)
        except ValueError:
            return
        if zone_settings != self.settings:
            self.settings = zone_settings
            self.zones.settings = zone_settings
            self.engine.settings = zone_settings
        volume = (settings or {}).get("volume")
        if type(volume) is int and 0 <= volume <= 100:
            self.mixer.volume = volume

    def sense(self, samples: list[Sample]) -> None:
        for sample in samples:
            if sample.token is None:
                self.zones.reading(sample.value, sample.at_ms)
            else:
                self.beacon(sample.token, sample.value, sample.at_ms)

    def beacon(self, token: str, rssi: float, now_ms: int) -> None:
        if token in self.endpoint.visits:
            self.presence.seen(token, rssi, now_ms)

    def refresh(self) -> None:
        signature = tuple(
            (row.get("id"), row.get("audio_digest"), row.get("murmur_digest"))
            for row in self.endpoint.manifest
        )
        if signature == self.signature:
            return
        clips: dict[str, PlaybackClip] = {}
        audio: dict[str, AudioClip] = {}
        murmurs: dict[str, AudioClip] = {}
        for row in self.endpoint.manifest:
            language = row.get("language_id")
            revision = row.get("id")
            if not isinstance(language, str) or not isinstance(revision, str):
                continue
            if row.get("purpose") != "whisper":
                continue
            whisper = self._load(row.get("audio_digest"))
            murmur = self._load(row.get("murmur_digest"))
            if whisper is None or murmur is None:
                continue
            clips[language] = PlaybackClip(whisper.duration_ms, revision)
            audio[language] = whisper
            murmurs[language] = murmur
        self.clips, self.audio, self.murmurs = clips, audio, murmurs
        self.signature = signature
        self._evict()

    def _evict(self) -> None:
        needed = self.in_use | {
            value
            for row in self.endpoint.manifest
            for key in ("audio_digest", "murmur_digest")
            if isinstance(value := row.get(key), str)
        }
        self.cache.evict(keep=needed)

    def tick(self, now_ms: int) -> None:
        self.refresh()
        self.presence.keep(set(self.endpoint.visits))
        zone = self.zones.update(now_ms)
        visits = self.visits()
        holding = any(
            self.endpoint.may_continue(visit.journey, now_ms + STOP_MARGIN_MS)
            for visit in visits.values()
        )
        starting = holding and any(
            self.endpoint.may_start(visit.journey, now_ms) for visit in visits.values()
        )
        previous = self.engine.current
        light_on = bool((self.endpoint.settings or {}).get("light", True))
        events = self.engine.update(
            now_ms, zone, self.presence, visits, self.clips, holding, light_on, starting
        )
        self._audio(now_ms, zone, previous, holding, starting)
        self.light.show(self.engine.light)
        self.mixer.pump(now_ms)
        for event in events:
            self._emit(event, now_ms)

    def visits(self) -> dict[str, Visit]:
        result: dict[str, Visit] = {}
        for token, row in self.endpoint.visits.items():
            journey = row.get("journey")
            generation = row.get("generation")
            language = row.get("language")
            if (
                isinstance(journey, str)
                and isinstance(generation, int)
                and not isinstance(generation, bool)
                and isinstance(language, str)
            ):
                result[token] = Visit(token, journey, generation, language)
        return result

    def audible(self, _object_id: str) -> str:
        self.refresh()
        language = next(iter(self.audio), None)
        if language is None:
            return "failed"
        self.mixer.set_murmur(None)
        self.mixer.play(self.audio[language])
        return "played"

    def _audio(
        self, now_ms: int, zone: str, previous: object, holding: bool, starting: bool
    ) -> None:
        current = self.engine.current
        if current is not previous:
            clip = None if current is None else self.audio.get(current.language)
            if clip is not None:
                self.in_use = {clip.path.name}
                self.mixer.play(clip)
            else:
                self.mixer.stop(STOP_FADE_MS)
                self.in_use = set()
                self._evict()
        gain = {NOTICE: NOTICE_MURMUR_GAIN, LEAN_IN: LEAN_IN_MURMUR_GAIN}.get(zone)
        language = self._nearest_language(now_ms)
        murmur = self.murmurs.get(language) if language is not None else None
        wanted = holding and (starting or self.murmuring) and current is None
        if wanted and murmur is not None and gain is not None:
            self.mixer.set_murmur(murmur, gain)
            self.murmuring = True
        else:
            self.mixer.set_murmur(None)
            self.murmuring = False

    def _nearest_language(self, now_ms: int) -> str | None:
        best: tuple[float, str] | None = None
        for token, row in self.endpoint.visits.items():
            language = row.get("language")
            level = self.presence.level_of(token, now_ms)
            if not isinstance(language, str) or level is None:
                continue
            if language not in self.murmurs:
                continue
            if best is None or level > best[0]:
                best = (level, language)
        return None if best is None else best[1]

    def _load(self, digest: object) -> AudioClip | None:
        if not isinstance(digest, str):
            return None
        path = self.cache.path(digest)
        if path is None:
            return None
        try:
            return AudioClip.load(path)
        except (ValueError, OSError, wave.Error):
            return None

    def _emit(self, event: Event, now_ms: int) -> None:
        if self.endpoint.object_id is None or self.endpoint.story is None:
            return
        row = self.endpoint.visits.get(event.token)
        if row is None or row.get("journey") != event.journey:
            return
        scope = {
            "journey": event.journey,
            "generation": event.generation,
            "story": self.endpoint.story,
            "gate_rev": self.endpoint.epochs.get("gate_rev", 0),
        }
        body: dict[str, object] = {
            "object": self.endpoint.object_id,
            "occurrence_ms": now_ms,
            "language": event.language,
        }
        if event.kind != "notice":
            body["playback"] = event.playback
            body["version"] = event.version
        try:
            self.endpoint.queue_event(event.kind, scope, body, now_ms)
        except ValueError:
            return
