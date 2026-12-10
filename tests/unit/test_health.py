from pathlib import Path

from nodes.health import fault, temperature_mc


def test_temperature_is_read_in_thousandths(tmp_path: Path) -> None:
    zone = tmp_path / "temp"
    zone.write_text("48250\n")
    assert temperature_mc(zone) == 48_250


def test_a_missing_thermal_zone_reports_nothing(tmp_path: Path) -> None:
    assert temperature_mc(tmp_path / "missing") is None


def test_the_fault_names_what_needs_attention() -> None:
    assert fault(audio=True, sensor=False, storage_free=0) == "audio"
    assert fault(audio=False, sensor=True, storage_free=0) == "sensor"
    assert fault(audio=False, sensor=False, storage_free=-1) == "storage"
    assert fault(audio=False, sensor=False, storage_free=1) == "none"
