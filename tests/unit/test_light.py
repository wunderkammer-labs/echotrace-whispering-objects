import sys

import pytest

from nodes.light import BRIGHTNESS, STATES, GpioLight, NullLight


class FakePin:
    def __init__(self) -> None:
        self.value = 0.0
        self.closed = False

    def close(self) -> None:
        self.closed = True


def test_the_light_records_each_state() -> None:
    light = NullLight()
    for state in STATES:
        light.show(state)
        assert light.state == state


def test_an_unknown_state_is_refused() -> None:
    with pytest.raises(ValueError):
        NullLight().show("strobe")


def test_the_gpio_light_sets_a_colour_and_a_brightness() -> None:
    pins = (FakePin(), FakePin(), FakePin())
    light = GpioLight(*pins)
    light.show("heard")
    level = BRIGHTNESS["heard"]
    assert pins[0].value == pytest.approx(0.42 * level)
    assert pins[1].value == pytest.approx(1.0 * level)
    light.show("off")
    assert [pin.value for pin in pins] == [0.0, 0.0, 0.0]
    light.close()
    assert all(pin.closed for pin in pins)


def test_a_missing_gpio_library_falls_back_to_the_null_light(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "gpiozero", None)
    from nodes.light import build

    light = build("n1", {"device": "gpiozero", "red_pin": 12, "green_pin": 13, "blue_pin": 26})
    assert isinstance(light, NullLight)
