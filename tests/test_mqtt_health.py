"""Tests for MQTT broker connectivity checks."""
from __future__ import annotations

import json
import socket
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from hub.config_loader import (
    AnalyticsConfig,
    HubConfig,
    NarrativeConfig,
    SecurityConfig,
)
import hub.mqtt_health as mqtt_health_module
from hub.dashboard_app import DashboardContext, ContentManager
from hub.hub_listener import HubListener


def _config(tmp_path: Path) -> HubConfig:
    return HubConfig(
        broker_host="127.0.0.1",
        broker_port=1883,
        dashboard_host="127.0.0.1",
        dashboard_port=8080,
        default_language="en",
        logs_dir=tmp_path / "logs",
        analytics=AnalyticsConfig(),
        narrative=NarrativeConfig(required_fragments_to_unlock=4),
        security=SecurityConfig(require_basic_auth=False),
    )


# ------------------------------------------------------------------ check_mqtt_connection

class _MockSocket:
    """A socket that tracks whether close() was called."""
    def __init__(self) -> None:
        self.closed = False
    def close(self) -> None:
        self.closed = True


def test_check_mqtt_connection_succeeds() -> None:
    """Successful TCP connect should return True and close the socket."""
    mock_sock = _MockSocket()
    with patch.object(socket, "create_connection", return_value=mock_sock):
        result = mqtt_health_module.check_mqtt_connection("127.0.0.1", 1883)
    assert result is True
    assert mock_sock.closed


def test_check_mqtt_connection_fails_on_oserror() -> None:
    """Connection refused should return False."""
    def _raise(*args: Any, **kwargs: Any) -> None:
        raise OSError("connection refused")
    with patch.object(socket, "create_connection", side_effect=_raise):
        result = mqtt_health_module.check_mqtt_connection("127.0.0.1", 1883)
    assert result is False


def test_check_mqtt_connection_fails_on_timeout() -> None:
    """Connection timeout should return False."""
    def _raise(*args: Any, **kwargs: Any) -> None:
        raise socket.timeout("timed out")
    with patch.object(socket, "create_connection", side_effect=_raise):
        result = mqtt_health_module.check_mqtt_connection("127.0.0.1", 1883)
    assert result is False


def test_check_mqtt_connection_fails_on_gaierror() -> None:
    """DNS resolution failure should return False."""
    def _raise(*args: Any, **kwargs: Any) -> None:
        raise socket.gaierror("Name or service not known")
    with patch.object(socket, "create_connection", side_effect=_raise):
        result = mqtt_health_module.check_mqtt_connection("nonexistent.invalid", 1883)
    assert result is False


# ------------------------------------------------------------------ get_mqtt_status

def test_get_mqtt_status_connected(tmp_path: Path) -> None:
    """When broker is reachable, status should show connected=True."""
    config = _config(tmp_path)
    with patch.object(
        mqtt_health_module, "check_mqtt_connection", return_value=True
    ):
        result = mqtt_health_module.get_mqtt_status(config)
    assert result == {
        "connected": True,
        "broker": "127.0.0.1:1883",
        "error": None,
    }


def test_get_mqtt_status_disconnected(tmp_path: Path) -> None:
    """When broker is unreachable, status should show connected=False with error."""
    config = _config(tmp_path)
    with patch.object(
        mqtt_health_module, "check_mqtt_connection", return_value=False
    ):
        result = mqtt_health_module.get_mqtt_status(config)
    assert result["connected"] is False
    assert result["broker"] == "127.0.0.1:1883"
    assert "Cannot reach MQTT broker" in result["error"]


# ------------------------------------------------------------------ HubListener retry behavior

class _FailingMQTT:
    """MQTT client that raises on connect for N calls, then succeeds."""
    def __init__(self, fail_count: int = 2) -> None:
        self._fail_count = fail_count
        self._connect_calls = 0
        self.connected = False
    def connect(self, *args: Any, **kwargs: Any) -> None:
        self._connect_calls += 1
        if self._connect_calls <= self._fail_count:
            raise OSError("connection refused")
        self.connected = True
    def loop_start(self) -> None:
        pass
    def loop_stop(self) -> None:
        pass
    def disconnect(self) -> None:
        pass
    def subscribe(self, topic: str) -> None:
        pass


def test_hub_listener_retries_on_connect_failure(tmp_path: Path) -> None:
    """HubListener.start() should retry 3 times before raising."""
    config = _config(tmp_path)
    failing_client = _FailingMQTT(fail_count=2)
    listener = HubListener(config=config, mqtt_client=failing_client)
    # Should succeed on the 3rd attempt (after 2 failures)
    listener.start()
    assert failing_client.connected is True
    assert failing_client._connect_calls == 3
    listener.stop()


def test_hub_listener_raises_after_exhausted_retries(tmp_path: Path) -> None:
    """HubListener.start() should raise RuntimeError after all retries fail."""
    config = _config(tmp_path)
    always_failing = _FailingMQTT(fail_count=10)
    listener = HubListener(config=config, mqtt_client=always_failing)
    with pytest.raises(RuntimeError, match="Cannot start hub"):
        listener.start()


def test_hub_listener_succeeds_on_first_attempt(tmp_path: Path) -> None:
    """When broker is available immediately, no retries should occur."""
    config = _config(tmp_path)
    good_client = _FailingMQTT(fail_count=0)
    listener = HubListener(config=config, mqtt_client=good_client)
    listener.start()
    assert good_client.connected is True
    assert good_client._connect_calls == 1
    listener.stop()


# ------------------------------------------------------------------ DashboardContext integration

def test_dashboard_context_mqtt_status_method_exists(tmp_path: Path) -> None:
    """DashboardContext should expose mqtt_status()."""
    config = _config(tmp_path)
    ctx = DashboardContext(
        config=config,
        content_manager=ContentManager(),
        accessibility={"global": {}, "presets": {}, "per_node_overrides": {}},
        staff_settings={},
    )
    status = ctx.mqtt_status()
    assert isinstance(status, dict)
    assert "connected" in status
    assert "broker" in status
    assert "error" in status


# ------------------------------------------------------------------ NodeService graceful degradation

class _NodeFailingMQTT:
    """MQTT client that fails connect but node should keep running."""
    def __init__(self, fail_count: int = 3) -> None:
        self._fail_count = fail_count
        self._connect_calls = 0
        self.published = []
        self.subscriptions = []
    def connect(self, *args: Any, **kwargs: Any) -> None:
        self._connect_calls += 1
        if self._connect_calls <= self._fail_count:
            raise OSError("connection refused")
    def loop_start(self) -> None:
        pass
    def publish(self, topic: str, payload: str, qos: int = 0, retain: bool = False) -> object:
        self.published.append((topic, payload))
        class Info:
            rc = 0
        return Info()
    def subscribe(self, topic: str) -> None:
        self.subscriptions.append(topic)


def test_node_service_continues_without_mqtt(tmp_path: Path) -> None:
    """NodeService should keep running even when MQTT connect fails repeatedly."""
    from pi_nodes.node_service import NodeService
    from pi_nodes.proximity_sensor import MockProximitySensor

    audio_file = tmp_path / "clip.mp3"
    audio_file.write_text("dummy", encoding="utf-8")
    config_data = {
        "node_id": "test-node",
        "role": "whisper",
        "language_default": "en",
        "gpio": {"led_pin": 18, "haptic_pin": 23},
        "proximity": {
            "min_mm": 100,
            "max_mm": 1200,
            "story_threshold_mm": 700,
            "hysteresis_mm": 50,
        },
        "audio": {"fragment_file": str(audio_file), "volume": 0.6},
        "accessibility": {
            "captions": False,
            "visual_pulse": False,
            "proximity_glow": True,
            "mobility_buffer_ms": 0,
            "repeat": 0,
            "pace": 1.0,
            "safety_limiter": True,
        },
    }
    config_path = tmp_path / "node_config.yaml"
    config_path.write_text(json.dumps(config_data), encoding="utf-8")
    mqtt_client = _NodeFailingMQTT(fail_count=3)
    service = NodeService(
        config_path=config_path,
        sensor=MockProximitySensor([900]),
        mqtt_client=mqtt_client,
    )
    # Node should still be able to run proximity sensing loop
    result = service.run_once(now=0.0)
    assert result["node_id"] == "test-node"
    assert result["distance_mm"] == 900


def test_node_service_connect_mqtt_retries_three_times(tmp_path: Path) -> None:
    """_connect_mqtt should attempt exactly 3 times before giving up."""
    from pi_nodes.node_service import NodeService
    from pi_nodes.proximity_sensor import MockProximitySensor

    audio_file = tmp_path / "clip.mp3"
    audio_file.write_text("dummy", encoding="utf-8")
    config_data = {
        "node_id": "test-node",
        "role": "whisper",
        "language_default": "en",
        "gpio": {"led_pin": 18, "haptic_pin": 23},
        "proximity": {
            "min_mm": 100,
            "max_mm": 1200,
            "story_threshold_mm": 700,
            "hysteresis_mm": 50,
        },
        "audio": {"fragment_file": str(audio_file), "volume": 0.6},
        "accessibility": {
            "captions": False,
            "visual_pulse": False,
            "proximity_glow": True,
            "mobility_buffer_ms": 0,
            "repeat": 0,
            "pace": 1.0,
            "safety_limiter": True,
        },
    }
    config_path = tmp_path / "node_config.yaml"
    config_path.write_text(json.dumps(config_data), encoding="utf-8")
    mqtt_client = _NodeFailingMQTT(fail_count=10)  # Always fails
    service = NodeService(
        config_path=config_path,
        sensor=MockProximitySensor([900]),
        mqtt_client=mqtt_client,
    )
    service._connect_mqtt()
    assert mqtt_client._connect_calls == 3
