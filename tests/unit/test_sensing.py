import sys
import types

import pytest

from nodes.sensing import FixedFar, Injected, MedianFilter, Vl53L1X, build, open_source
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


def test_a_missing_sensor_falls_back_and_reports_a_fault(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken() -> None:
        raise OSError("no i2c")

    monkeypatch.setattr("nodes.sensing.Vl53L1X", lambda *a, **k: broken())
    source, faulty = open_source({"device": "vl53l1x"})
    assert isinstance(source, FixedFar)
    assert faulty is True


def test_a_present_sensor_reports_no_fault(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("nodes.sensing.Vl53L1X", lambda *a, **k: Injected())
    source, faulty = open_source({"device": "vl53l1x"})
    assert faulty is False
    assert isinstance(source, MedianFilter)


def test_build_selects_the_configured_device() -> None:
    assert isinstance(build({"device": "none"}), FixedFar)
    assert isinstance(build({}), MedianFilter)
