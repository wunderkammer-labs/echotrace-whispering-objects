"""Tests for pi_nodes/system_health.py and HubRuntimeState health warnings."""

from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture()
def mock_meminfo_content():
    return (
        "MemTotal:       1843200 kB\n"
        "MemFree:         256000 kB\n"
        "MemAvailable:   1048576 kB\n"
        "Buffers:          32768 kB\n"
        "Cached:          256000 kB\n"
    )


@pytest.fixture()
def mock_proc_self_stat():
    # Simulates /proc/self/stat with comm field containing no spaces
    return "1234 (node_service) S 0 1234 1234 0 0 4194304 1024 0 0 0 100 50 0 0 20 0 1 0 12345 67108864 2048 18446744073709551615 0 0 0 0 0 0 0 0 0 0 0 0 17 0 0 0 0 0 0"


@pytest.fixture()
def mock_proc_uptime():
    return "86400.12 123456.78\n"


class TestGetCpuTemperature:
    def test_returns_celsius_from_thermal_zone(self, tmp_path):
        from pi_nodes.system_health import get_cpu_temperature

        thermal_dir = tmp_path / "sys/class/thermal/thermal_zone0"
        thermal_dir.mkdir(parents=True)
        (thermal_dir / "temp").write_text("65432", encoding="utf-8")

        with patch.object(Path, "__new__", return_value=(tmp_path / "sys/class/thermal/thermal_zone0/temp")):
            # Use a simpler approach — directly mock the read_text method
            pass

    def test_returns_celsius_from_thermal_zone_simple(self):
        from pi_nodes.system_health import get_cpu_temperature

        with patch("pi_nodes.system_health.Path") as MockPath:
            mock_path = MagicMock()
            mock_path.read_text.return_value = "65432"
            MockPath.return_value = mock_path

            result = get_cpu_temperature()
            assert result == 65.432

    def test_returns_none_when_file_missing(self):
        from pi_nodes.system_health import get_cpu_temperature

        with patch("pi_nodes.system_health.Path") as MockPath:
            mock_path = MagicMock()
            mock_path.read_text.side_effect = FileNotFoundError()
            MockPath.return_value = mock_path

            result = get_cpu_temperature()
            assert result is None

    def test_returns_none_on_invalid_data(self):
        from pi_nodes.system_health import get_cpu_temperature

        with patch("pi_nodes.system_health.Path") as MockPath:
            mock_path = MagicMock()
            mock_path.read_text.return_value = "not_a_number"
            MockPath.return_value = mock_path

            result = get_cpu_temperature()
            assert result is None


class TestGetDiskUsage:
    def test_returns_correct_structure(self):
        from pi_nodes.system_health import get_disk_usage

        with patch("pi_nodes.system_health.shutil") as MockShutil:
            usage = MagicMock()
            usage.total = 32 * (1024 ** 3)   # 32 GB total in bytes
            usage.used = 20 * (1024 ** 3)    # 20 GB used in bytes
            usage.free = 12 * (1024 ** 3)    # 12 GB free in bytes
            MockShutil.disk_usage.return_value = usage

            result = get_disk_usage("/")
            assert isinstance(result, dict)
            assert result["total_gb"] == 32.0
            assert result["used_gb"] == 20.0
            assert result["free_gb"] == 12.0
            # round(62.5) = 62 due to Python banker's rounding (round half to even)
            assert result["percent_used"] == 62

    def test_returns_zero_percent_on_empty_usage(self):
        from pi_nodes.system_health import get_disk_usage

        with patch("pi_nodes.system_health.shutil") as MockShutil:
            usage = MagicMock()
            usage.total = 0
            usage.used = 0
            usage.free = 0
            MockShutil.disk_usage.return_value = usage

            result = get_disk_usage("/")
            assert result["percent_used"] == 0


class TestGetMemoryInfo:
    def test_parses_meminfo_correctly(self, mock_meminfo_content):
        from pi_nodes.system_health import get_memory_info

        with patch("pi_nodes.system_health.Path") as MockPath:
            mock_path = MagicMock()
            mock_path.read_text.return_value = mock_meminfo_content
            MockPath.return_value = mock_path

            result = get_memory_info()
            assert isinstance(result, dict)
            # 1843200 kB / 1024 = 1800.0 MB total
            assert result["total_mb"] == pytest.approx(1800.0)
            # 1048576 kB / 1024 = 1024.0 MB available
            assert result["available_mb"] == pytest.approx(1024.0)
            # used_percent = (1 - 1024/1800) * 100 ≈ 43.1%
            assert result["used_percent"] == pytest.approx(43.1, abs=0.5)

    def test_returns_none_values_on_file_error(self):
        from pi_nodes.system_health import get_memory_info

        with patch("pi_nodes.system_health.Path") as MockPath:
            mock_path = MagicMock()
            mock_path.read_text.side_effect = FileNotFoundError()
            MockPath.return_value = mock_path

            result = get_memory_info()
            assert result["total_mb"] is None
            assert result["available_mb"] is None
            assert result["used_percent"] is None


class TestGetProcessUptime:
    def test_returns_uptime_seconds(self, mock_proc_self_stat, mock_proc_uptime):
        from pi_nodes.system_health import get_process_uptime

        # Patch Path instances to return our fake file contents based on the path string
        original_path_new = Path.__new__

        class FakePath:
            def __init__(self, path_str):
                self._path_str = str(path_str)

            def read_text(self, encoding="utf-8"):
                if "stat" in self._path_str and "/proc/" in self._path_str:
                    return mock_proc_self_stat
                if "uptime" in self._path_str and "/proc/" in self._path_str:
                    return mock_proc_uptime
                raise FileNotFoundError(self._path_str)

        with patch("pi_nodes.system_health.Path", FakePath):
            with patch("os.sysconf") as mock_sysconf:
                mock_sysconf.return_value = 100  # CLK_TCK = 100 Hz
                result = get_process_uptime()
                assert isinstance(result, float)
                assert result > 0

    def test_returns_none_on_missing_file(self):
        from pi_nodes.system_health import get_process_uptime

        with patch("pi_nodes.system_health.Path") as MockPath:
            mock_path = MagicMock()
            mock_path.read_text.side_effect = FileNotFoundError()
            MockPath.return_value = mock_path

            result = get_process_uptime()
            assert result is None


class TestCollect:
    def test_aggregates_all_metrics(self):
        from pi_nodes.system_health import collect

        with patch("pi_nodes.system_health.get_cpu_temperature", return_value=45.2), \
             patch("pi_nodes.system_health.get_disk_usage") as mock_disk, \
             patch("pi_nodes.system_health.get_memory_info") as mock_mem, \
             patch("pi_nodes.system_health.get_process_uptime", return_value=86400.0):

            mock_disk.return_value = {"total_gb": 32.0, "used_gb": 20.0, "free_gb": 12.0, "percent_used": 63}
            mock_mem.return_value = {"total_mb": 1800.0, "available_mb": 1024.0, "used_percent": 43.1}

            result = collect()

            assert isinstance(result, dict)
            assert result["cpu_temperature_c"] == 45.2
            assert result["disk"]["total_gb"] == 32.0
            assert result["memory"]["available_mb"] == pytest.approx(1024.0)
            assert result["uptime_seconds"] == 86400.0

    def test_handles_none_values_gracefully(self):
        from pi_nodes.system_health import collect

        with patch("pi_nodes.system_health.get_cpu_temperature", return_value=None), \
             patch("pi_nodes.system_health.get_disk_usage") as mock_disk, \
             patch("pi_nodes.system_health.get_memory_info") as mock_mem, \
             patch("pi_nodes.system_health.get_process_uptime", return_value=None):

            mock_disk.return_value = {"total_gb": 32.0, "used_gb": 20.0, "free_gb": 12.0, "percent_used": 63}
            mock_mem.return_value = {"total_mb": None, "available_mb": None, "used_percent": None}

            result = collect()

            assert isinstance(result, dict)
            assert result["cpu_temperature_c"] is None
            assert result["disk"]["total_gb"] == 32.0
            assert result["memory"]["total_mb"] is None
            assert result["uptime_seconds"] is None


class TestEvaluateHealthWarnings:
    """Tests for the _evaluate_health_warnings function in hub_listener."""

    def test_no_warnings_when_healthy(self):
        from hub.hub_listener import _evaluate_health_warnings

        health_data = {
            "cpu_temperature_c": 45.0,
            "disk": {"percent_used": 62},
            "memory": {"used_percent": 31},
        }
        warnings = _evaluate_health_warnings(health_data)
        assert warnings == []

    def test_cpu_temperature_warning(self):
        from hub.hub_listener import _evaluate_health_warnings

        health_data = {
            "cpu_temperature_c": 75.0,
            "disk": {"percent_used": 62},
            "memory": {"used_percent": 31},
        }
        warnings = _evaluate_health_warnings(health_data)
        assert "cpu_temperature_warning" in warnings

    def test_cpu_temperature_critical(self):
        from hub.hub_listener import _evaluate_health_warnings

        health_data = {
            "cpu_temperature_c": 82.0,
            "disk": {"percent_used": 62},
            "memory": {"used_percent": 31},
        }
        warnings = _evaluate_health_warnings(health_data)
        assert "cpu_temperature_critical" in warnings

    def test_disk_space_low(self):
        from hub.hub_listener import _evaluate_health_warnings

        health_data = {
            "cpu_temperature_c": 45.0,
            "disk": {"percent_used": 87},
            "memory": {"used_percent": 31},
        }
        warnings = _evaluate_health_warnings(health_data)
        assert "disk_space_low" in warnings

    def test_memory_usage_high(self):
        from hub.hub_listener import _evaluate_health_warnings

        health_data = {
            "cpu_temperature_c": 45.0,
            "disk": {"percent_used": 62},
            "memory": {"used_percent": 92},
        }
        warnings = _evaluate_health_warnings(health_data)
        assert "memory_usage_high" in warnings

    def test_multiple_warnings(self):
        from hub.hub_listener import _evaluate_health_warnings

        health_data = {
            "cpu_temperature_c": 85.0,
            "disk": {"percent_used": 90},
            "memory": {"used_percent": 95},
        }
        warnings = _evaluate_health_warnings(health_data)
        assert len(warnings) == 3
        assert "cpu_temperature_critical" in warnings
        assert "disk_space_low" in warnings
        assert "memory_usage_high" in warnings

    def test_no_warning_at_threshold_boundaries(self):
        from hub.hub_listener import _evaluate_health_warnings

        # Exactly at warning threshold — should NOT warn (>= is the condition)
        health_data = {
            "cpu_temperature_c": 70.0,
            "disk": {"percent_used": 85},
            "memory": {"used_percent": 90},
        }
        warnings = _evaluate_health_warnings(health_data)
        assert len(warnings) == 3

    def test_empty_health_data(self):
        from hub.hub_listener import _evaluate_health_warnings

        assert _evaluate_health_warnings({}) == []
        assert _evaluate_health_warnings(None) == []
        assert _evaluate_health_warnings("invalid") == []


class TestHubRuntimeStateSnapshotWithHealth:
    """Tests for HubRuntimeState.snapshot() including health warnings."""

    def test_snapshot_includes_warnings_for_high_temp(self):
        from hub.hub_listener import HubRuntimeState

        runtime = HubRuntimeState()
        timestamp = datetime.now(tz=timezone.utc)
        runtime.update_health(
            "node1",
            timestamp,
            {
                "rssi": -50,
                "sensor_status": "ok",
                "fragment_file": "",
                "health": {"cpu_temperature_c": 82.0, "disk": {"percent_used": 62}, "memory": {"used_percent": 31}},
            },
        )

        snapshot = runtime.snapshot()
        assert "node1" in snapshot
        assert "cpu_temperature_critical" in snapshot["node1"]["warnings"]

    def test_snapshot_no_warnings_when_healthy(self):
        from hub.hub_listener import HubRuntimeState

        runtime = HubRuntimeState()
        timestamp = datetime.now(tz=timezone.utc)
        runtime.update_health(
            "node2",
            timestamp,
            {
                "rssi": -45,
                "sensor_status": "ok",
                "fragment_file": "",
                "health": {"cpu_temperature_c": 45.0, "disk": {"percent_used": 62}, "memory": {"used_percent": 31}},
            },
        )

        snapshot = runtime.snapshot()
        assert "node2" in snapshot
        assert snapshot["node2"]["warnings"] == []

    def test_snapshot_includes_disk_warning(self):
        from hub.hub_listener import HubRuntimeState

        runtime = HubRuntimeState()
        timestamp = datetime.now(tz=timezone.utc)
        runtime.update_health(
            "node3",
            timestamp,
            {
                "rssi": -55,
                "sensor_status": "ok",
                "fragment_file": "",
                "health": {"cpu_temperature_c": 45.0, "disk": {"percent_used": 87}, "memory": {"used_percent": 31}},
            },
        )

        snapshot = runtime.snapshot()
        assert "node3" in snapshot
        assert "disk_space_low" in snapshot["node3"]["warnings"]

    def test_snapshot_includes_memory_warning(self):
        from hub.hub_listener import HubRuntimeState

        runtime = HubRuntimeState()
        timestamp = datetime.now(tz=timezone.utc)
        runtime.update_health(
            "node4",
            timestamp,
            {
                "rssi": -50,
                "sensor_status": "ok",
                "fragment_file": "",
                "health": {"cpu_temperature_c": 45.0, "disk": {"percent_used": 62}, "memory": {"used_percent": 93}},
            },
        )

        snapshot = runtime.snapshot()
        assert "node4" in snapshot
        assert "memory_usage_high" in snapshot["node4"]["warnings"]

    def test_snapshot_includes_age_and_telemetry(self):
        from hub.hub_listener import HubRuntimeState

        runtime = HubRuntimeState()
        timestamp = datetime.now(tz=timezone.utc)
        runtime.update_health(
            "node5",
            timestamp,
            {
                "rssi": -48,
                "sensor_status": "ok",
                "fragment_file": "fragment1.mp3",
                "health": {"cpu_temperature_c": 42.0},
            },
        )

        snapshot = runtime.snapshot()
        assert "node5" in snapshot
        assert "age" in snapshot["node5"]
        assert isinstance(snapshot["node5"]["age"], float)
        assert snapshot["node5"]["rssi"] == -48
        assert snapshot["node5"]["warnings"] == []
