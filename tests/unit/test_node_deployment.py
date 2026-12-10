import pytest

from nodes.ble import BleScan
from nodes.main import deployment, sensing_fault
from nodes.sense import Sense
from nodes.sensing import Injected
from nodes.zones import ZoneSettings


def test_a_deployment_file_without_tuning_uses_the_approved_values() -> None:
    settings, share = deployment({})
    assert settings == ZoneSettings()
    assert share == 0.6


def test_the_deployment_file_sets_the_signal_model_and_heard_share() -> None:
    settings, share = deployment(
        {"heard_share": 0.5, "signal": {"reference_dbm": -62, "body_loss_db": 10}}
    )
    assert (settings.reference_dbm, settings.body_loss_db) == (-62.0, 10.0)
    assert share == 0.5


@pytest.mark.parametrize("share", [0, 1.5, "most", True])
def test_a_bad_heard_share_stops_the_node_from_starting(share: object) -> None:
    with pytest.raises(ValueError):
        deployment({"heard_share": share})


def test_a_failed_bluetooth_scan_or_sensor_is_a_sensor_fault() -> None:
    sense = Sense(Injected())
    scan = BleScan()
    assert sensing_fault(False, sense, scan) is False
    scan.failure = "BleakError: no adapter"
    assert sensing_fault(False, sense, scan) is True
    assert sensing_fault(False, sense, None) is False
    sense.failed = True
    assert sensing_fault(False, sense, None) is True
    assert sensing_fault(True, Sense(Injected()), None) is True
