from array import array
from pathlib import Path
from uuid import UUID, uuid4

from nodes.audio import RATE, Mixer, NullOutput
from nodes.content import ContentCache, digest_of
from nodes.light import NullLight
from nodes.runtime import LEAN_IN_MURMUR_GAIN, NOTICE_MURMUR_GAIN, Runtime
from nodes.sense import Sample
from nodes.sensing import Injected
from nodes.sound import Sound
from nodes.zones import FAR_READING_MM, ZoneSettings
from tests.unit.test_audio import write_wav

NEAR = -60.0


class FakeEndpoint:
    def __init__(self, audio_digest: str, murmur_digest: str | None) -> None:
        self.object_id: str | None = str(UUID(int=7))
        self.story: str | None = str(UUID(int=8))
        self.epochs: dict[str, int] = {"gate_rev": 1}
        self.visits: dict[str, dict[str, object]] = {}
        self.settings: dict[str, object] | None = {"light": True}
        self.manifest: tuple[dict[str, object], ...] = (
            {
                "id": str(UUID(int=9)),
                "language_id": "en",
                "purpose": "whisper",
                "audio_digest": audio_digest,
                "murmur_digest": murmur_digest,
            },
        )
        self.events: list[tuple[str, dict[str, object], dict[str, object]]] = []
        self.permitted = True
        self.connected = True

    def queue_event(
        self, kind: str, scope: dict[str, object], body: dict[str, object], now_ms: int
    ) -> None:
        self.events.append((kind, scope, body))

    def may_continue(self, journey: str, now_ms: int) -> bool:
        return self.permitted

    def may_start(self, journey: str, now_ms: int) -> bool:
        return self.permitted and self.connected

    def audible(self, object_id: str) -> str:
        return "failed"


def build(tmp_path: Path) -> tuple[Runtime, FakeEndpoint, Mixer, Injected]:
    cache = ContentCache(tmp_path)
    samples = array("h", [1000] * (RATE // 2))
    whisper = write_wav(tmp_path / "whisper.wav", samples)
    audio_digest = digest_of(whisper.read_bytes())
    cache.store(audio_digest, whisper.read_bytes())
    murmur = write_wav(tmp_path / "murmur.wav", array("h", [400] * (RATE // 2)))
    murmur_digest = digest_of(murmur.read_bytes())
    cache.store(murmur_digest, murmur.read_bytes())
    endpoint = FakeEndpoint(audio_digest, murmur_digest)
    endpoint.visits["beacon-1"] = {
        "beacon": "beacon-1",
        "journey": str(uuid4()),
        "generation": 1,
        "language": "en",
    }
    source = Injected()
    mixer = Mixer(NullOutput())
    light = NullLight()
    runtime = Runtime(endpoint, ZoneSettings(), Sound(mixer, light), cache)
    return runtime, endpoint, mixer, source


def step(runtime: Runtime, source: Injected, now: int) -> None:
    reading = source.read_mm()
    runtime.sense([Sample(now, None, float(FAR_READING_MM if reading is None else reading))])
    runtime.tick(now)
    runtime.sound.step(now)


def drive(runtime: Runtime, source: Injected, until_ms: int) -> None:
    for now in range(0, until_ms + 1, 100):
        runtime.beacon("beacon-1", NEAR, now)
        step(runtime, source, now)


def test_a_listener_in_range_starts_playback_and_reports_it(tmp_path: Path) -> None:
    runtime, endpoint, mixer, source = build(tmp_path)
    source.set(500)
    drive(runtime, source, 1600)
    assert mixer.speaking is True
    kinds = [kind for kind, _, _ in endpoint.events]
    assert "playback.started" in kinds
    started = [body for kind, _, body in endpoint.events if kind == "playback.started"][0]
    assert started["object"] == endpoint.object_id
    assert started["language"] == "en"
    assert "playback" in started and "version" in started


def test_the_murmur_plays_in_the_notice_zone(tmp_path: Path) -> None:
    runtime, _, mixer, source = build(tmp_path)
    source.set(2500)
    drive(runtime, source, 300)
    assert mixer.murmur is not None
    assert runtime.engine.light == "murmur"


def test_losing_permission_fades_the_audio(tmp_path: Path) -> None:
    runtime, endpoint, mixer, source = build(tmp_path)
    source.set(500)
    drive(runtime, source, 1600)
    endpoint.permitted = False
    runtime.beacon("beacon-1", NEAR, 1700)
    step(runtime, source, 1700)
    assert mixer.fade_left_ms > 0


def test_the_audible_check_plays_the_object_whisper(tmp_path: Path) -> None:
    runtime, _, mixer, _ = build(tmp_path)
    assert runtime.audible("anything") == "played"
    runtime.sound.step(20)
    assert mixer.speaking is True


def test_a_bad_settings_order_is_ignored(tmp_path: Path) -> None:
    runtime, _, _, _ = build(tmp_path)
    runtime.apply({"notice_mm": 500, "lean_mm": 1200, "listen_mm": 700})
    assert runtime.settings == ZoneSettings()


def test_the_heard_share_comes_from_the_deployment(tmp_path: Path) -> None:
    runtime, endpoint, mixer, _ = build(tmp_path)
    configured = Runtime(
        endpoint,
        ZoneSettings(),
        Sound(mixer, NullLight()),
        ContentCache(tmp_path),
        heard_share=0.25,
    )
    assert configured.engine.heard_share == 0.25
    assert runtime.engine.heard_share == 0.6


def test_only_whisper_revisions_become_the_whisper(tmp_path: Path) -> None:
    runtime, endpoint, _, _ = build(tmp_path)
    rows = list(endpoint.manifest)
    rows.append(
        {
            "id": str(UUID(int=99)),
            "language_id": "en",
            "purpose": "prompt",
            "audio_digest": rows[0]["audio_digest"],
            "murmur_digest": None,
        }
    )
    endpoint.manifest = tuple(rows)
    runtime.refresh()
    assert runtime.clips["en"].content_version == rows[0]["id"]


def test_content_is_loaded_from_the_cache(tmp_path: Path) -> None:
    runtime, _, _, _ = build(tmp_path)
    runtime.refresh()
    assert "en" in runtime.clips
    assert isinstance(runtime.clips["en"].duration_ms, int)
    assert runtime.clips["en"].duration_ms > 0


def test_a_token_that_is_not_checked_out_never_wakes_the_object(tmp_path: Path) -> None:
    runtime, endpoint, mixer, source = build(tmp_path)
    source.set(500)
    for now in range(0, 3001, 100):
        runtime.beacon("stranger", NEAR, now)
        step(runtime, source, now)
    assert runtime.zones.zone == "silent"
    assert mixer.murmur is None
    assert runtime.engine.light == "off"
    assert endpoint.events == []


def test_a_token_checked_in_mid_visit_stops_counting(tmp_path: Path) -> None:
    runtime, endpoint, mixer, source = build(tmp_path)
    source.set(2500)
    drive(runtime, source, 300)
    assert runtime.zones.zone == "notice"
    endpoint.visits.clear()
    for now in range(400, 4001, 100):
        runtime.beacon("beacon-1", NEAR, now)
        step(runtime, source, now)
    assert runtime.zones.zone == "silent"
    assert mixer.murmur is None


def test_no_playback_starts_once_the_link_is_lost(tmp_path: Path) -> None:
    runtime, endpoint, mixer, source = build(tmp_path)
    endpoint.connected = False
    source.set(500)
    drive(runtime, source, 3000)
    assert runtime.engine.current is None
    assert mixer.speaking is False
    assert mixer.murmur is None
    assert [kind for kind, _, _ in endpoint.events] == ["notice"]


def test_a_disconnected_object_keeps_its_running_playback_until_the_deadline(
    tmp_path: Path,
) -> None:
    runtime, endpoint, mixer, source = build(tmp_path)
    source.set(500)
    drive(runtime, source, 1600)
    endpoint.connected = False
    runtime.beacon("beacon-1", NEAR, 1700)
    step(runtime, source, 1700)
    assert mixer.speaking is True
    assert runtime.engine.light == "playing"


def test_the_light_goes_dark_when_permission_ends(tmp_path: Path) -> None:
    runtime, endpoint, _, source = build(tmp_path)
    source.set(2500)
    drive(runtime, source, 300)
    assert runtime.engine.light == "murmur"
    endpoint.permitted = False
    runtime.beacon("beacon-1", NEAR, 400)
    step(runtime, source, 400)
    assert runtime.engine.light == "off"


def test_replaced_content_keeps_the_playing_file_until_the_playback_ends(
    tmp_path: Path,
) -> None:
    runtime, endpoint, mixer, source = build(tmp_path)
    source.set(500)
    drive(runtime, source, 1600)
    assert mixer.speaking is True
    old = str(endpoint.manifest[0]["audio_digest"])
    replacement = write_wav(tmp_path / "new.wav", array("h", [300] * (RATE // 4)))
    digest = digest_of(replacement.read_bytes())
    runtime.cache.store(digest, replacement.read_bytes())
    runtime.cache.low_water_bytes = 0
    endpoint.manifest = ({**endpoint.manifest[0], "id": str(UUID(int=10)), "audio_digest": digest},)
    step(runtime, source, 1700)
    assert runtime.cache.path(old) is not None
    assert runtime.engine.current is not None
    assert runtime.engine.current.version == str(UUID(int=9))
    for now in range(1800, 2400, 100):
        runtime.beacon("beacon-1", NEAR, now)
        step(runtime, source, now)
    assert runtime.engine.current is None or runtime.engine.current.version != str(UUID(int=9))
    assert runtime.cache.path(old) is None


def test_the_murmur_rises_from_notice_to_lean_in(tmp_path: Path) -> None:
    runtime, _, mixer, source = build(tmp_path)
    source.set(2500)
    drive(runtime, source, 300)
    assert runtime.zones.zone == "notice"
    assert mixer.murmur_target == NOTICE_MURMUR_GAIN
    source.set(1000)
    for now in range(400, 801, 100):
        runtime.beacon("beacon-1", NEAR, now)
        step(runtime, source, now)
    assert runtime.zones.zone == "lean_in"
    assert mixer.murmur_target == LEAN_IN_MURMUR_GAIN > NOTICE_MURMUR_GAIN


def test_a_language_without_its_murmur_plays_nothing(tmp_path: Path) -> None:
    runtime, endpoint, mixer, source = build(tmp_path)
    endpoint.manifest = ({**endpoint.manifest[0], "murmur_digest": None},)
    source.set(500)
    drive(runtime, source, 3000)
    assert runtime.clips == {}
    assert mixer.speaking is False
    assert not [kind for kind, _, _ in endpoint.events if kind == "playback.started"]


def test_nothing_is_reported_while_the_object_has_no_grant(tmp_path: Path) -> None:
    runtime, endpoint, _, source = build(tmp_path)
    endpoint.permitted = False
    source.set(2500)
    drive(runtime, source, 1000)
    assert runtime.engine.noticed
    assert endpoint.events == []
