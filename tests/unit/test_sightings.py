import pytest

from hub.services.sightings import HubRadio, Sighting, battery_level


@pytest.mark.parametrize(
    ("millivolts", "level"),
    [(3000, "ok"), (2800, "ok"), (2799, "low"), (2500, "low"), (2499, "very_low"), (0, "very_low")],
)
def test_battery_voltage_becomes_the_spec_level(millivolts: int, level: str) -> None:
    assert battery_level(millivolts) == level


def test_the_hub_radio_refuses_an_impossible_voltage() -> None:
    radio = HubRadio()
    radio.observe(Sighting("beacon-1", -60, 1, battery_mv=3000))
    with pytest.raises(ValueError):
        radio.observe(Sighting("beacon-2", -60, 1, battery_mv=70_000))
