import sys
import types

import pytest

from nodes.sensing import FixedFar, Injected, MedianFilter, Vl53L1X, build
from nodes.zones import FAR_READING_MM


def test_fixed_far_reads_the_configured_distance() -> None:
    assert FixedFar().read_mm() == FAR_READING_MM


def test_the_injected_source_can_be_set_and_cleared() -> None:
    source = Injected()
    source.set(700)
    assert source.read_mm() == 700
    source.set(None)
    assert source.read_mm() is None


def test_the_median_filter_ignores_one_spike() -> None:
    source = Injected()
    filtered = MedianFilter(source)
    source.set(1000)
    assert filtered.read_mm() == 1000
    assert filtered.read_mm() == 1000
    source.set(4000)
    assert filtered.read_mm() == 1000


def test_the_driver_wraps_the_upstream_library(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    class FakeSensor:
        def __init__(self, i2c_bus: int, i2c_address: int) -> None:
            calls.append(f"open:{i2c_bus}:{i2c_address}")
            self.distance = 640

        def open(self) -> None:
            pass

        def start_ranging(self, mode: int) -> None:
            calls.append(f"range:{mode}")

        def check_for_data_ready(self) -> bool:
            return True

        def get_distance(self) -> int:
            return self.distance

        def stop_ranging(self) -> None:
            calls.append("stop")

        def close(self) -> None:
            calls.append("close")

    module = types.SimpleNamespace(VL53L1X=FakeSensor)
    monkeypatch.setitem(sys.modules, "vl53l1x", module)
    sensor = Vl53L1X()
    assert sensor.read_mm() == 640
    sensor.sensor.distance = 0
    assert sensor.read_mm() is None
    sensor.close()
    assert calls[-2:] == ["stop", "close"]


def test_build_selects_the_configured_device() -> None:
    assert isinstance(build({"device": "none"}), FixedFar)
    assert isinstance(build({}), MedianFilter)
