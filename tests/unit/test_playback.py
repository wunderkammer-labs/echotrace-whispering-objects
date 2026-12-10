from uuid import UUID

from nodes.playback import Clip, Event, PlaybackEngine, Visit
from nodes.zones import LEAN_IN, LISTEN, NOTICE, Presence, ZoneSettings

CLIP = Clip(duration_ms=10_000, content_version="v1")
CLIPS = {"en": CLIP, "fr": CLIP}
NEAR = -60.0
FAR = -95.0


def engine() -> PlaybackEngine:
    return PlaybackEngine(ZoneSettings())


def visits(**languages: str) -> dict[str, Visit]:
    return {
        token: Visit(token=token, journey=f"j-{token}", generation=1, language=language)
        for token, language in languages.items()
    }


def run(
    drive: PlaybackEngine,
    presence: Presence,
    people: dict[str, Visit],
    start_ms: int,
    end_ms: int,
    *,
    zone: str = LISTEN,
    level: float = NEAR,
    permitted: bool = True,
    step: int = 100,
) -> list[Event]:
    events: list[Event] = []
    for now in range(start_ms, end_ms + 1, step):
        for token in people:
            presence.seen(token, level, now)
        events.extend(drive.update(now, zone, presence, people, CLIPS, permitted))
    return events


def pairs(events: list[Event], kind: str) -> list[tuple[str, str]]:
    return [(event.token, event.language) for event in events if event.kind == kind]


def kinds(events: list[Event]) -> list[str]:
    return [event.kind for event in events]


def test_a_token_in_listen_starts_one_playback() -> None:
    drive = engine()
    events = run(drive, Presence(), visits(t1="en"), 0, 1000)
    assert kinds(events).count("playback.started") == 1
    assert kinds(events).count("notice") == 1
    assert drive.light == "playing"


def test_an_absent_token_gets_no_notice() -> None:
    drive = engine()
    presence = Presence()
    people = visits(t1="en", t2="en")
    events = []
    for now in range(0, 101, 50):
        presence.seen("t1", NEAR, now)
        events.extend(drive.update(now, LISTEN, presence, people, CLIPS, True))
    noticed = [event.token for event in events if event.kind == "notice"]
    assert noticed == ["t1"]


def test_the_playback_id_is_a_canonical_uuid() -> None:
    drive = engine()
    events = run(drive, Presence(), visits(t1="en"), 0, 100)
    started = [event for event in events if event.kind == "playback.started"][0]
    assert started.playback == str(UUID(started.playback))


def test_the_light_is_a_murmur_outside_listen() -> None:
    drive = engine()
    presence = Presence()
    presence.seen("t1", NEAR, 0)
    drive.update(0, NOTICE, presence, visits(t1="en"), CLIPS, True)
    assert drive.light == "murmur"


def test_heard_credit_needs_sixty_percent_of_the_playback() -> None:
    drive = engine()
    presence = Presence()
    people = visits(t1="en")
    assert "whisper.heard" not in kinds(run(drive, presence, people, 0, 5_900))
    events = run(drive, presence, people, 6_000, 6_000)
    heard = [event for event in events if event.kind == "whisper.heard"]
    assert len(heard) == 1
    assert heard[0].share == 0.6
    assert heard[0].token == "t1"


def test_a_late_arrival_is_replayed_at_the_end_of_the_playback() -> None:
    drive = engine()
    presence = Presence()
    first = visits(t1="en")
    run(drive, presence, first, 0, 2000)
    both = visits(t1="en", t2="en")
    early = run(drive, presence, both, 2_100, 9_900)
    assert "playback.started" not in kinds(early)
    waits = [event for event in early if event.kind == "playback.late_arrival"]
    assert [(event.token, event.language) for event in waits] == [("t2", "en")]
    assert drive.current is not None
    assert waits[0].playback == drive.current.playback_id
    events = run(drive, presence, both, 10_000, 10_000)
    started = [event for event in events if event.kind == "playback.started"]
    assert len(started) == 1
    assert started[0].token == "t2"
    assert drive.current is not None
    assert list(drive.current.listeners) == ["t2"]


def test_two_languages_take_turns_with_no_cross_credit() -> None:
    drive = engine()
    presence = Presence()
    people = visits(t1="en", t2="fr")
    events = run(drive, presence, people, 0, 9_900)
    credited = [event for event in events if event.kind == "whisper.heard"]
    assert [event.token for event in credited] == ["t1"]
    after = run(drive, presence, people, 10_000, 10_000)
    started = [event for event in after if event.kind == "playback.started"]
    assert [event.language for event in started] == ["fr"]
    assert drive.current is not None
    assert list(drive.current.listeners) == ["t2"]


def test_leaving_before_the_share_earns_nothing() -> None:
    drive = engine()
    presence = Presence()
    people = visits(t1="en")
    events = run(drive, presence, people, 0, 2_900)
    near = run(drive, presence, people, 3_000, 3_100, level=FAR)
    assert "whisper.heard" not in kinds(events + near)


def test_returning_after_hearing_replays_without_waiting() -> None:
    drive = engine()
    presence = Presence()
    people = visits(t1="en")
    run(drive, presence, people, 0, 6_000)
    assert drive.heard.get(("t1", "j-t1")) is True
    run(drive, presence, people, 6_100, 7_000, level=FAR)
    assert drive.current is None
    events = run(drive, presence, people, 7_100, 7_400)
    assert kinds(events).count("playback.started") == 1


def test_a_token_reused_for_a_new_journey_is_noticed_again() -> None:
    drive = engine()
    presence = Presence()
    presence.seen("t1", NEAR, 0)
    first = {"t1": Visit("t1", "j1", 1, "en")}
    events = []
    for now in range(0, 101, 50):
        presence.seen("t1", NEAR, now)
        events.extend(drive.update(now, LISTEN, presence, first, CLIPS, True))
    assert [event.kind for event in events].count("notice") == 1
    second = {"t1": Visit("t1", "j2", 1, "en")}
    events = []
    for now in range(150, 251, 50):
        presence.seen("t1", NEAR, now)
        events.extend(drive.update(now, LISTEN, presence, second, CLIPS, True))
    assert [event.kind for event in events].count("notice") == 1


def test_a_staying_token_never_loops() -> None:
    drive = engine()
    presence = Presence()
    people = visits(t1="en")
    started = kinds(run(drive, presence, people, 0, 40_000)).count("playback.started")
    assert started == 1


def test_withdrawing_the_language_mid_playback_keeps_the_credit() -> None:
    drive = engine()
    presence = Presence()
    run(drive, presence, visits(t1="en"), 0, 2000)
    events = run(drive, presence, visits(t1="fr"), 2_100, 6_100)
    heard = [event for event in events if event.kind == "whisper.heard"]
    assert [event.language for event in heard] == ["en"]


def test_losing_the_lease_stops_playback() -> None:
    drive = engine()
    presence = Presence()
    people = visits(t1="en")
    run(drive, presence, people, 0, 1000)
    assert drive.current is not None
    run(drive, presence, people, 1_100, 1_100, permitted=False)
    assert drive.current is None


def test_the_light_switch_is_honoured() -> None:
    drive = engine()
    presence = Presence()
    presence.seen("t1", NEAR, 0)
    drive.update(0, LEAN_IN, presence, visits(t1="en"), CLIPS, True, light_on=False)
    assert drive.light == "off"


def test_a_late_arrival_is_reported_once_even_if_it_steps_away_and_back() -> None:
    drive = engine()
    presence = Presence()
    run(drive, presence, visits(t1="en"), 0, 2000)
    both = visits(t1="en", t2="en")
    events = run(drive, presence, both, 2_100, 3_000)
    for now in range(3_100, 4_100, 100):
        presence.seen("t1", NEAR, now)
        presence.seen("t2", FAR, now)
        events.extend(drive.update(now, LISTEN, presence, both, CLIPS, True))
    events.extend(run(drive, presence, both, 4_100, 9_900))
    assert kinds(events).count("playback.late_arrival") == 1


def test_a_listener_who_steps_away_mid_playback_is_replayed_on_return() -> None:
    drive = engine()
    presence = Presence()
    both = visits(t1="en", t2="en")
    run(drive, presence, both, 0, 1000)
    for now in range(1_100, 3_000, 100):
        presence.seen("t1", NEAR, now)
        presence.seen("t2", FAR, now)
        drive.update(now, LISTEN, presence, both, CLIPS, True)
    events = run(drive, presence, both, 3_000, 10_000)
    assert "playback.late_arrival" not in kinds(events)
    started = [event for event in events if event.kind == "playback.started"]
    assert [event.token for event in started] == ["t2"]


def test_after_withdrawal_visits_fall_back_to_the_main_language() -> None:
    drive = engine()
    presence = Presence()
    run(drive, presence, visits(t1="fr"), 0, 2000)
    assert drive.current is not None and drive.current.language == "fr"
    fallen_back = visits(t1="en", t2="en")
    events = run(drive, presence, fallen_back, 2_100, 10_000)
    heard = pairs(events, "whisper.heard")
    assert heard[0] == ("t1", "fr")
    assert ("t2", "fr") not in heard
    started = pairs(events, "playback.started")
    assert started == [("t2", "en")]
    run(drive, presence, fallen_back, 10_100, 12_000, level=FAR)
    events = run(drive, presence, fallen_back, 12_100, 22_500)
    started = pairs(events, "playback.started")
    assert ("t1", "en") in started


def test_a_token_that_stops_advertising_earns_no_more_credit() -> None:
    drive = engine()
    presence = Presence()
    both = visits(t1="en", t2="en")
    run(drive, presence, both, 0, 2_000)
    events: list[Event] = []
    for now in range(2_100, 9_901, 100):
        presence.seen("t1", NEAR, now)
        events.extend(drive.update(now, LISTEN, presence, both, CLIPS, True))
    assert pairs(events, "whisper.heard") == [("t1", "en")]
