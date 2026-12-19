import time
import wave
from collections.abc import Callable
from typing import Protocol
from uuid import uuid4

from nodes.audio import Clip as AudioClip
from nodes.content import ContentCache
from nodes.playback import Clip as PlaybackClip
from nodes.playback import Event, PlaybackEngine, Visit
from nodes.sense import Sample
from nodes.sound import Playback, Sound
from nodes.zones import LEAN_IN, NOTICE, Presence, ZoneModel, ZoneSettings

STOP_FADE_MS = 1500
NOTICE_MURMUR_GAIN = 0.35
LEAN_IN_MURMUR_GAIN = 0.7
STOP_MARGIN_MS = STOP_FADE_MS + 100


def monotonic_ms() -> int:
    return time.monotonic_ns() // 1_000_000


class Endpoint(Protocol):
    object_id: str | None
    story: str | None
    epochs: dict[str, int]
    visits: dict[str, dict[str, object]]
    manifest: tuple[dict[str, object], ...]
    settings: dict[str, object] | None
    connected: bool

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
        sound: Sound,
        cache: ContentCache,
        heard_share: float = 0.6,
        role: str = "whisper",
        clock: Callable[[], int] = monotonic_ms,
    ) -> None:
        self.endpoint = endpoint
        self.role = role
        self.sound = sound
        self.cache = cache
        self.settings = settings
        self.presence = Presence()
        self.gallery_observations: dict[str, tuple[object, object, int]] = {}
        self.zones = ZoneModel(settings, self.presence)
        self.engine = PlaybackEngine(settings, heard_share)
        self.clips: dict[str, PlaybackClip] = {}
        self.audio: dict[str, AudioClip] = {}
        self.murmurs: dict[str, AudioClip] = {}
        self.signature: tuple[tuple[object, ...], ...] = ()
        self.in_use: set[str] = set()
        self.murmuring = False
        self.secrets: dict[str, AudioClip] = {}
        self.placed_tag: str | None = None
        self.last_visit: tuple[str, int] | None = None
        self.placement: dict[str, object] | None = None
        self.private: dict[str, object] | None = None
        self.output: Playback | None = None
        self.reported = False
        self.pending: dict[str, object] | None = None
        self.expires_ms = 0
        self.answered = False
        self.clock = clock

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
            self.sound.volume(volume)

    def sense(self, samples: list[Sample]) -> None:
        for sample in samples:
            if sample.token is None:
                self.zones.reading(sample.value, sample.at_ms)
            else:
                self.beacon(sample.token, sample.value, sample.at_ms)

    def beacon(self, token: str, rssi: float, now_ms: int) -> None:
        if token in self.endpoint.visits:
            self.presence.seen(token, rssi, now_ms)
            self._gallery_observation(token, now_ms)

    def reset_gallery(self) -> None:
        self.gallery_observations.clear()

    def _gallery_observation(self, token: str, now_ms: int) -> None:
        row = self.endpoint.visits.get(token)
        if row is not None:
            previous = self.gallery_observations.get(token)
            if previous is None or now_ms > previous[2]:
                self.gallery_observations[token] = (
                    row.get("journey"), row.get("generation"), now_ms,
                )

    def gallery_samples(self, now_ms: int) -> list[dict[str, object]]:
        self.gallery_observations = {
            token: (journey, generation, at_ms)
            for token, (journey, generation, at_ms) in self.gallery_observations.items()
            if 0 <= now_ms - at_ms <= 10_000 and token in self.endpoint.visits
            and journey == self.endpoint.visits[token].get("journey")
            and generation == self.endpoint.visits[token].get("generation")
        }
        return [
            {"journey": journey, "generation": generation, "at_ms": at_ms}
            for journey, generation, at_ms in self.gallery_observations.values()
            if isinstance(journey, str) and type(generation) is int
        ]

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
        if self.role == "mystery":
            self.secrets = {}
            self.signature = signature
            self._evict()
            return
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
        if self.role == "mystery":
            self._observe_output(now_ms)
            self._drain(now_ms)
            self.sound.show("off")
            return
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
        self.sound.show(self.engine.light)
        for event in events:
            if self.endpoint.may_continue(event.journey, now_ms):
                self._emit(event, now_ms)

    def _observe_output(self, now_ms: int) -> None:
        private, output = self.private, self.output
        if private is None or output is None:
            return
        if output.started_ms is not None and not self.reported:
            self._send_private(f"{private['kind']}.started", private, output.started_ms)
            self.reported = True
        if output.finished or output.failed:
            self._stop_private(now_ms)
        elif not self.endpoint.may_continue(str(private["journey"]), now_ms + STOP_MARGIN_MS):
            self._stop_private(now_ms)

    def _private_clip(
        self, revision: str, kind: str, language: str | None = None
    ) -> AudioClip | None:
        purposes = ("prompt", "general") if kind == "prompt" else ("conclusion",)
        for row in self.endpoint.manifest:
            if row.get("id") != revision or row.get("purpose") not in purposes:
                continue
            if language is not None and row.get("language_id") != language:
                return None
            if revision not in self.secrets:
                clip = self._load(row.get("audio_digest"))
                if clip is None:
                    return None
                self.secrets = {revision: clip}
            return self.secrets[revision]
        return None

    def _drain(self, now_ms: int) -> None:
        instruction = self.pending
        placement = self.placement
        if instruction is None or placement is None:
            return
        if now_ms >= self.expires_ms:
            self.pending = None
            return
        journey = str(placement["journey"])
        if not self.endpoint.connected or not self.endpoint.may_continue(journey, now_ms):
            self.pending = None
            return
        if not self.endpoint.may_start(journey, now_ms):
            return
        if not self.endpoint.may_continue(journey, now_ms + STOP_MARGIN_MS):
            return
        kind = str(instruction["kind"])
        revision = str(instruction["revision"])
        language = str(instruction["language"])
        clip = self._private_clip(revision, kind, language)
        if clip is None:
            return
        self.pending = None
        self.private = {
            "playback": str(uuid4()), "kind": kind, "revision": revision,
            "language": language, "placement": placement["id"],
            "journey": journey, "generation": placement["generation"],
        }
        self.in_use = {clip.path.name}
        self.reported = False
        self.output = self.sound.play(clip)

    def reader(self, tag: str | None, now_ms: int) -> None:
        if self.role != "mystery":
            return
        if tag is not None:
            self._gallery_observation(tag, now_ms)
        self._observe_output(now_ms)
        previous = self.placement
        row = self.endpoint.visits.get(tag) if tag is not None else None
        journey = row.get("journey") if row is not None else None
        generation = row.get("generation") if row is not None else None
        paired = (
            isinstance(journey, str)
            and isinstance(generation, int)
            and not isinstance(generation, bool)
        )
        if tag == self.placed_tag:
            unchanged = (
                previous is not None
                and paired
                and (previous["journey"], previous["generation"]) == (journey, generation)
            )
            if unchanged:
                return
        else:
            self.placed_tag = tag
            self.last_visit = None
        if previous is not None:
            self.placement = None
            self.pending = None
            if self.private is not None:
                self._stop_private(now_ms)
            self._report("removal", previous, now_ms, {"placement": previous["id"]})
        if tag is None or not paired or self.last_visit == (journey, generation):
            return
        if not self.endpoint.may_start(str(journey), now_ms):
            return
        assert isinstance(journey, str) and isinstance(generation, int)
        self.last_visit = (journey, generation)
        self.answered = False
        self.expires_ms = now_ms + 60_000
        state = {"id": str(uuid4()), "journey": journey, "generation": generation}
        self.placement = state
        self._report("placement", state, now_ms, {"placement": state["id"]})

    def play(self, instruction: dict[str, object]) -> None:
        self.refresh()
        placement = self.placement
        if self.role != "mystery" or placement is None:
            return
        if instruction.get("id") != placement["id"]:
            return
        kind = instruction.get("kind")
        revision = instruction.get("revision")
        language = instruction.get("language")
        if kind not in ("prompt", "conclusion") or not isinstance(revision, str):
            return
        if not isinstance(language, str):
            return
        valid = instruction.get("valid_ms", 60_000)
        if type(valid) is not int or valid <= 0 or self.answered or not self.endpoint.connected:
            return
        now = self.clock()
        self.answered = True
        self.expires_ms = min(self.expires_ms, now + valid)
        self.pending = instruction
        self._drain(now)

    def _stop_private(self, now_ms: int) -> None:
        private = self.private
        if private is None:
            return
        self.private = None
        self.pending = None
        if self.output is not None and not self.output.finished:
            if self.output.started_ms is None:
                self.output.cancelled = True
            self.sound.stop(STOP_FADE_MS)
        self.output = None
        self.in_use.clear()
        if self.reported:
            self._send_private("playback.ended", private, now_ms)

    def _send_private(self, kind: str, private: dict[str, object], now_ms: int) -> None:
        state = {"journey": private["journey"], "generation": private["generation"]}
        self._report(
            kind,
            state,
            now_ms,
            {
                "playback": private["playback"],
                "version": private["revision"],
                "language": private["language"],
                "placement": private["placement"],
            },
        )

    def _report(
        self,
        kind: str,
        state: dict[str, object],
        now_ms: int,
        extra: dict[str, object] | None = None,
    ) -> None:
        if self.endpoint.object_id is None or self.endpoint.story is None:
            return
        scope = {
            "journey": state["journey"],
            "generation": state["generation"],
            "story": self.endpoint.story,
            "gate_rev": self.endpoint.epochs.get("gate_rev", 0),
        }
        body = {"object": self.endpoint.object_id, "occurrence_ms": now_ms}
        if extra is not None:
            body.update(extra)
        try:
            self.endpoint.queue_event(kind, scope, body, now_ms)
        except (ValueError, ConnectionError):
            return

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

    def audible(self, _object_id: str, version: str | None = None) -> Playback | None:
        self.refresh()
        if self.private is not None or self.engine.current is not None:
            return None
        if self.role == "mystery":
            clip = self._private_clip(version, "conclusion") if version else None
        else:
            clip = next(
                (
                    self._load(row.get("audio_digest"))
                    for row in self.endpoint.manifest
                    if version is not None and row.get("id") == version
                    and row.get("purpose") == "whisper"
                ),
                None,
            )
        if clip is None:
            return None
        self.sound.murmur(None)
        return self.sound.play(clip)

    def _audio(
        self, now_ms: int, zone: str, previous: object, holding: bool, starting: bool
    ) -> None:
        current = self.engine.current
        if current is not previous:
            clip = None if current is None else self.audio.get(current.language)
            if clip is not None:
                self.in_use = {clip.path.name}
                self.sound.play(clip)
            else:
                self.sound.stop(STOP_FADE_MS)
                self.in_use = set()
                self._evict()
        gain = {NOTICE: NOTICE_MURMUR_GAIN, LEAN_IN: LEAN_IN_MURMUR_GAIN}.get(zone)
        language = self._nearest_language(now_ms)
        murmur = self.murmurs.get(language) if language is not None else None
        wanted = holding and (starting or self.murmuring) and current is None
        if wanted and murmur is not None and gain is not None:
            self.sound.murmur(murmur, gain)
            self.murmuring = True
        else:
            self.sound.murmur(None)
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
