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
from nodes.trail import Trail
from nodes.zones import LEAN_IN, NOTICE, Presence, ZoneModel, ZoneSettings
from shared.incidents import record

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

    def refusal(self, journey: str) -> str: ...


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
        self.trail = Trail()
        self.problems: dict[str, str] = {}
        self.whisper: tuple[Playback, dict[str, str]] | None = None

    def apply(self, settings: dict[str, object] | None) -> None:
        try:
            zone_settings = self.settings.from_sync(settings)
        except ValueError as error:
            record("settings", "settings_refused", "refused", error=error, repeats=True)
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
        else:
            self.trail.stranger(token, rssi, now_ms)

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
        if signature == self.signature and not self._download_finished():
            return
        while self.cache.replaced:
            self.problems.pop(self.cache.replaced.pop(), None)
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

    def _download_finished(self) -> bool:
        return any(
            isinstance(digest := row.get(key), str)
            and (
                digest in self.cache.replaced
                or self.problems.get(digest) == "not_downloaded"
                and self.cache.path(digest) is not None
            )
            for row in self.endpoint.manifest
            for key in ("audio_digest", "murmur_digest")
        )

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
        self._follow(now_ms, zone, visits, previous)
        self._audio(now_ms, zone, previous, holding, starting)
        self.sound.show(self.engine.light)
        for event in events:
            if self.endpoint.may_continue(event.journey, now_ms):
                self._emit(event, now_ms)
            else:
                record(
                    "events", "event_not_sent", "refused", kind=event.kind,
                    reason=self.endpoint.refusal(event.journey), playback=event.playback,
                    attempt=self.trail.attempt(event.token), journey=event.journey,
                )

    def _follow(
        self, now_ms: int, zone: str, visits: dict[str, Visit], previous: object
    ) -> None:
        tracked = {token: seen.level for token, seen in self.presence.tracked(now_ms).items()}
        engine = self.engine
        self._watch_whisper()
        self.trail.moved(zone, self.zones.distance(), max(tracked.values(), default=None))
        if engine.ended is not None:
            self.trail.ended(*engine.ended)
        self.trail.follow(tracked, visits)
        if engine.current is not None and engine.current is not previous:
            self.trail.chosen(engine.current)
        for token in tracked:
            if token in visits:
                visit = visits[token]
                self.trail.refused(
                    token, self._refusal(visit, now_ms, zone), journey=visit.journey,
                    language=visit.language,
                )

    def _refusal(self, visit: Visit, now_ms: int, zone: str) -> str:
        current = self.engine.current
        if current is not None and visit.token in current.listeners:
            return ""
        if not self.engine.listening(zone, self.presence, visit.token, now_ms):
            return ""
        if not self.endpoint.may_start(visit.journey, now_ms):
            return self.endpoint.refusal(visit.journey) or "no_permission"
        if visit.language not in self.clips:
            return self._content_problem("whisper", visit.language)
        if current is not None:
            return "another_playing"
        if self.engine.served.get((visit.token, visit.journey)):
            return "already_played"
        return ""

    def _content_problem(self, purpose: str, language: str, revision: str | None = None) -> str:
        for row in self.endpoint.manifest:
            if row.get("language_id") != language:
                continue
            if revision is None and row.get("purpose") != purpose:
                continue
            if revision is not None and row.get("id") != revision:
                continue
            for key in ("audio_digest", "murmur_digest"):
                digest = row.get(key)
                if key == "murmur_digest" and purpose != "whisper":
                    continue
                if not isinstance(digest, str):
                    return "no_recording"
                problem = self.problems.get(digest)
                if problem:
                    return problem
        return "no_recording"

    def _watch_whisper(self) -> None:
        if self.whisper is None:
            return
        output, context = self.whisper
        if output.started_ms is not None and not context.get("heard"):
            context["heard"] = "yes"
            self._note_sound("audio_started", "ok", "", context)
        if output.failed or output.finished:
            self.whisper = None
            if output.finished:
                self._note_sound("audio_finished", "ok", "", context)
            elif self.sound.failed:
                self._note_sound("audio_failed", "failed", "output_failed", context)
            else:
                self._note_sound("audio_stopped", "ok", "", context)

    def _note_sound(
        self, event: str, outcome: str, reason: str, context: dict[str, str]
    ) -> None:
        record(
            "playback", event, outcome, reason=reason, attempt=context["attempt"],
            playback=context["playback"], volume=self.sound.mixer.volume,
        )

    def _observe_output(self, now_ms: int) -> None:
        private, output = self.private, self.output
        if private is None or output is None:
            return
        if output.started_ms is not None and not self.reported:
            self._send_private(f"{private['kind']}.started", private, output.started_ms)
            self.reported = True
            self._note_answer("audio_started", "ok", "", private["placement"],
                              playback=private["playback"], volume=self.sound.mixer.volume)
        if output.finished or output.failed:
            self._stop_private(
                now_ms, "finished" if output.finished
                else "output_failed" if self.sound.failed else "interrupted",
            )
        elif not self.endpoint.may_continue(str(private["journey"]), now_ms + STOP_MARGIN_MS):
            self._stop_private(now_ms, "permission_lost")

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
        spot = str(placement["id"])
        journey = str(placement["journey"])
        if now_ms >= self.expires_ms:
            self.pending = None
            self._note_answer(
                "answer_expired", "failed", self.trail.refusals.get(spot, "too_late"), spot,
            )
            return
        if not self.endpoint.connected or not self.endpoint.may_continue(journey, now_ms):
            self.pending = None
            self._note_answer(
                "answer_cancelled", "refused", self.endpoint.refusal(journey), spot,
            )
            return
        if not self.endpoint.may_start(journey, now_ms):
            self._waiting(spot, self.endpoint.refusal(journey) or "no_permission")
            return
        if not self.endpoint.may_continue(journey, now_ms + STOP_MARGIN_MS):
            self._waiting(spot, "permission_ending")
            return
        kind = str(instruction["kind"])
        revision = str(instruction["revision"])
        language = str(instruction["language"])
        clip = self._private_clip(revision, kind, language)
        if clip is None:
            self._waiting(spot, self._content_problem(kind, language, revision))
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
        self._note_answer(
            "playback_chosen", "ok", "", spot, playback=self.private["playback"], kind=kind,
            version=revision, language=language, duration_ms=clip.duration_ms,
        )

    def _waiting(self, spot: str, reason: str) -> None:
        self.trail.refused(spot, reason, attempt=spot, event="answer_waiting")

    def _note_answer(
        self, event: str, outcome: str, reason: str, spot: object, **context: object
    ) -> None:
        record("playback", event, outcome, reason=reason, attempt=str(spot), more=context)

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
                self._stop_private(now_ms, "token_removed")
            self.trail.refusals.clear()
            self._note_answer("token_removed", "ok", "", previous["id"], token=self.placed_tag)
            self._report("removal", previous, now_ms, {"placement": previous["id"]})
        if tag is None or self.last_visit == (journey, generation):
            return
        if not paired or not self.endpoint.may_start(str(journey), now_ms):
            self.trail.refused(
                tag, self.endpoint.refusal(str(journey)) or "no_permission"
                if paired else "visit_not_current", event="token_placed",
            )
            return
        assert isinstance(journey, str) and isinstance(generation, int)
        self.last_visit = (journey, generation)
        self.answered = False
        self.expires_ms = now_ms + 60_000
        state = {"id": str(uuid4()), "journey": journey, "generation": generation}
        self.placement = state
        self._note_answer("token_placed", "ok", "", state["id"], token=tag, journey=journey)
        self._report("placement", state, now_ms, {"placement": state["id"]})

    def play(self, instruction: dict[str, object]) -> None:
        self.refresh()
        placement = self.placement
        if self.role != "mystery":
            return
        kind = instruction.get("kind")
        revision = instruction.get("revision")
        language = instruction.get("language")
        valid = instruction.get("valid_ms", 60_000)
        ignored = ""
        if placement is None or instruction.get("id") != placement["id"]:
            ignored = "token_removed"
        elif (
            kind not in ("prompt", "conclusion") or not isinstance(revision, str)
            or not isinstance(language, str) or type(valid) is not int or valid <= 0
        ):
            ignored = "not_understood"
        elif self.answered:
            ignored = "already_answered"
        elif not self.endpoint.connected:
            ignored = "not_connected"
        self._note_answer(
            "answer_received", "refused" if ignored else "ok", ignored, instruction.get("id"),
            kind=kind, version=revision, language=language,
        )
        if ignored:
            return
        assert isinstance(valid, int)
        now = self.clock()
        self.answered = True
        self.expires_ms = min(self.expires_ms, now + valid)
        self.pending = instruction
        self._drain(now)

    def _stop_private(self, now_ms: int, reason: str) -> None:
        private = self.private
        if private is None:
            return
        self._note_answer(
            "playback_ended", "failed" if reason == "output_failed" else "ok", reason,
            private["placement"], playback=private["playback"],
        )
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
            record("events", "event_not_sent", "refused", reason="no_object", kind=kind)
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
        except (ValueError, ConnectionError) as error:
            record(
                "events", "event_not_sent", "failed", error=error, kind=kind,
                attempt=str(body.get("placement") or ""),
            )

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
            record("check", "test_not_played", "refused", reason="already_playing")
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
            record(
                "check", "test_not_played", "failed", reason="no_usable_recording",
                version=version,
            )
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
                assert current is not None
                self.whisper = (self.sound.play(clip), {
                    "playback": current.playback_id,
                    "attempt": self.trail.attempt(next(iter(current.listeners), "")),
                })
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
            self._unavailable(digest, "not_downloaded")
            return None
        try:
            clip = AudioClip.load(path)
        except (ValueError, OSError, wave.Error, EOFError) as error:
            if self.problems.get(digest) != "unreadable":
                self.cache.doubt(digest)
            self._unavailable(digest, "unreadable", error)
            return None
        self.problems.pop(digest, None)
        return clip

    def _unavailable(self, digest: str, reason: str, error: Exception | None = None) -> None:
        self.problems[digest] = reason
        record(
            "content", "content_unavailable", "failed", reason=reason, error=error,
            repeats=True, digest=digest,
        )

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
        if attempt := self.trail.attempt(event.token):
            body["attempt"] = attempt
        if event.kind != "notice":
            body["playback"] = event.playback
            body["version"] = event.version
        try:
            self.endpoint.queue_event(event.kind, scope, body, now_ms)
        except ValueError as error:
            record(
                "events", "event_not_sent", "failed", error=error, kind=event.kind,
                attempt=self.trail.attempt(event.token),
            )
