from typing import Protocol

from shared.incidents import record

STATES = {
    "off": (0.0, 0.0, 0.0),
    "murmur": (1.0, 0.62, 0.36),
    "playing": (1.0, 0.72, 0.5),
    "heard": (0.42, 1.0, 0.82),
}
BRIGHTNESS = {"off": 0.0, "murmur": 0.18, "playing": 0.6, "heard": 0.75}


class Light(Protocol):
    def show(self, state: str) -> None: ...

    def close(self) -> None: ...


class NullLight:
    def __init__(self) -> None:
        self.state = "off"

    def show(self, state: str) -> None:
        if state not in STATES:
            raise ValueError("Unknown light state")
        self.state = state

    def close(self) -> None:
        pass


class GpioLight:
    def __init__(self, red: object, green: object, blue: object) -> None:
        self.pins = (red, green, blue)
        self.state = "off"
        self.show("off")

    def show(self, state: str) -> None:
        if state not in STATES:
            raise ValueError("Unknown light state")
        self.state = state
        red, green, blue = STATES[state]
        level = BRIGHTNESS[state]
        for pin, colour in zip(self.pins, (red, green, blue), strict=True):
            pin.value = colour * level  # type: ignore[attr-defined]

    def close(self) -> None:
        self.show("off")
        for pin in self.pins:
            pin.close()  # type: ignore[attr-defined]


def _pin(value: object) -> int:
    if type(value) is not int or value < 0:
        raise ValueError("Invalid GPIO pin")
    return value


def build(role: str, config: dict[str, object]) -> Light:
    if config.get("device") != "gpiozero":
        return NullLight()
    try:
        import gpiozero  # type: ignore[import-not-found]

        return GpioLight(
            gpiozero.PWMLED(_pin(config["red_pin"])),
            gpiozero.PWMLED(_pin(config["green_pin"])),
            gpiozero.PWMLED(_pin(config["blue_pin"])),
        )
    except Exception as error:
        record("light", "light_unavailable", "failed", error=error)
        return NullLight()
