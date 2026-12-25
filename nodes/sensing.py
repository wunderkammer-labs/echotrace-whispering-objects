import time
from typing import Protocol

from nodes.zones import FAR_READING_MM
from shared.incidents import record

DEFAULT_ADDRESS = 0x29


class DistanceSource(Protocol):
    def read_mm(self) -> int | None: ...

    def close(self) -> None: ...


class FixedFar:
    def read_mm(self) -> int | None:
        return FAR_READING_MM

    def close(self) -> None:
        pass


class Injected:
    def __init__(self) -> None:
        self.value: int | None = None

    def set(self, millimetres: int | None) -> None:
        self.value = millimetres

    def read_mm(self) -> int | None:
        return self.value

    def close(self) -> None:
        pass


class Vl53L1X:
    def __init__(self, i2c_bus: int = 1, address: int = DEFAULT_ADDRESS) -> None:
        from VL53L1X import VL53L1X  # type: ignore[import-not-found]

        self.sensor = VL53L1X(i2c_bus=i2c_bus, i2c_address=address)
        self.sensor.open()
        self.sensor.start_ranging(2)
        self.opened = True

    def read_mm(self) -> int | None:
        if not self.opened:
            return None
        deadline = time.monotonic() + 0.2
        while not self.sensor.check_for_data_ready():
            if time.monotonic() >= deadline:
                record("sensor", "distance_late", "failed", reason="no_answer", repeats=True)
                return None
            time.sleep(0.002)
        millimetres = self.sensor.get_distance()
        return None if millimetres <= 0 else int(millimetres)

    def close(self) -> None:
        if self.opened:
            self.sensor.stop_ranging()
            self.sensor.close()
            self.opened = False


def _number(value: object, fallback: int) -> int:
    if value is None:
        return fallback
    if type(value) is not int:
        raise ValueError("Invalid sensor setting")
    return value


def build(config: dict[str, object]) -> DistanceSource:
    device = config.get("device")
    if device == "vl53l1x":
        return Vl53L1X(
            _number(config.get("i2c_bus"), 1),
            _number(config.get("address"), DEFAULT_ADDRESS),
        )
    return FixedFar()


def open_source(config: dict[str, object]) -> tuple[DistanceSource, bool]:
    if config.get("device") != "vl53l1x":
        return build(config), False
    try:
        return build(config), False
    except Exception as error:
        record("sensor", "sensor_unavailable", "failed", error=error)
        return FixedFar(), True
