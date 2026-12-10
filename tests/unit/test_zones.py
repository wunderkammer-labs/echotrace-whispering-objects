import pytest

from nodes.zones import (
    LEAN_IN,
    LISTEN,
    NOTICE,
    SILENT,
    Presence,
    ZoneModel,
    ZoneSettings,
    level_at,
)

NEAR = -60.0


def model() -> tuple[ZoneModel, Presence]:
    presence = Presence()
    return ZoneModel(ZoneSettings(), presence), presence


def test_the_default_levels_follow_the_approved_mapping() -> None:
    assert level_at(700) == pytest.approx(-66.35, abs=0.05)
    assert level_at(1200) == pytest.approx(-73.4, abs=0.1)
    assert level_at(3000) == pytest.approx(-85.3, abs=0.1)


def test_distance_alone_never_enters_a_zone() -> None:
    zones, _ = model()
    for now in range(0, 4000, 50):
        zones.reading(400, now)
        assert zones.update(now) == SILENT


def test_a_token_alone_gives_notice_only() -> None:
    zones, presence = model()
    presence.seen("t1", NEAR, 0)
    for now in range(0, 2000, 100):
        zones.reading(5000, now)
        assert zones.update(now) == NOTICE


def test_listen_needs_one_and_a_half_seconds_of_agreement() -> None:
    zones, presence = model()
    presence.seen("t1", NEAR, 0)
    for now in range(0, 1500, 50):
        zones.reading(500, now)
        zone = zones.update(now)
        assert zone in {SILENT, LEAN_IN}
    zones.update(1500)
    assert zones.zone == LISTEN


def test_stepping_back_inside_the_buffer_keeps_listen() -> None:
    zones, presence = model()
    presence.seen("t1", NEAR, 0)
    zones.reading(500, 0)
    zones.update(0)
    zones.update(1500)
    assert zones.zone == LISTEN
    for now in range(1500, 4000, 50):
        presence.seen("t1", NEAR, now)
        zones.distances.clear()
        zones.reading(850, now)
        assert zones.update(now) == LISTEN


def test_walking_away_leaves_listen_after_two_seconds() -> None:
    zones, presence = model()
    presence.seen("t1", NEAR, 0)
    zones.reading(500, 0)
    zones.update(0)
    zones.update(1500)
    presence.seen("t1", NEAR, 1500)
    zones.distances.clear()
    zones.reading(950, 1500)
    assert zones.update(1500) == LISTEN
    assert zones.update(3499) == LISTEN
    assert zones.update(3500) == LEAN_IN


def test_a_dead_battery_reads_as_not_seen() -> None:
    zones, presence = model()
    presence.seen("t1", NEAR, 0)
    zones.reading(5000, 0)
    assert zones.update(0) == NOTICE
    assert zones.update(2999) == NOTICE
    assert zones.update(3000) == NOTICE
    assert zones.update(6000) == SILENT


def test_zone_settings_parse_the_hub_names() -> None:
    settings = ZoneSettings().from_sync(
        {"notice_mm": 2600, "lean_mm": 1100, "listen_mm": 650, "volume": 80, "light": True}
    )
    assert settings == ZoneSettings(notice_mm=2600, lean_mm=1100, listen_mm=650)


def test_zone_settings_reject_an_impossible_order() -> None:
    with pytest.raises(ValueError):
        ZoneSettings(notice_mm=500, lean_mm=1200, listen_mm=700)


def test_the_signal_constants_come_from_the_deployment_file() -> None:
    standard = ZoneSettings()
    tuned = ZoneSettings.from_deployment({"reference_dbm": -65, "body_loss_db": 0})
    assert tuned.listen_level == pytest.approx(standard.listen_level + 6)
    synced = tuned.from_sync({"notice_mm": 2600, "lean_mm": 1100, "listen_mm": 650})
    assert (synced.reference_dbm, synced.body_loss_db) == (-65.0, 0.0)


def test_an_implausible_signal_constant_is_refused() -> None:
    with pytest.raises(ValueError):
        ZoneSettings.from_deployment({"reference_dbm": "loud"})
    with pytest.raises(ValueError):
        ZoneSettings.from_deployment({"body_loss_db": 90})
