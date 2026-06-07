"""Tests for the node configuration validator."""

from __future__ import annotations

import pytest

from pi_nodes.config_validator import validate_node_config


def _valid_base() -> dict:
    """Return a minimal valid config for testing."""
    return {
        "node_id": "object-1",
        "role": "whisper",
        "gpio": {"led_pin": 18, "haptic_pin": 23},
        "proximity": {
            "min_mm": 100,
            "max_mm": 1200,
            "story_threshold_mm": 700,
            "hysteresis_mm": 50,
        },
        "audio": {"volume": 0.7},
        "accessibility": {"repeat": 0, "pace": 1.0},
    }


# --- Valid configs ---------------------------------------------------------


def test_valid_config_passes():
    valid, errors = validate_node_config(_valid_base())
    assert valid is True
    assert errors == []


def test_minimal_config_without_gpio_passes():
    config = {**_valid_base()}
    del config["gpio"]
    valid, errors = validate_node_config(config)
    assert valid is True
    assert errors == []


def test_minimal_config_with_partial_proximity_passes():
    config = {**_valid_base(), "proximity": {"min_mm": 100}}
    valid, errors = validate_node_config(config)
    assert valid is True
    assert errors == []


# --- node_id validation ----------------------------------------------------


def test_empty_node_id_fails():
    config = _valid_base()
    del config["node_id"]
    valid, errors = validate_node_config(config)
    assert valid is False
    assert any("required" in e.lower() for e in errors)


def test_blank_node_id_fails():
    config = {**_valid_base(), "node_id": "   "}
    # node_id becomes "" after strip check — but we don't strip, so it's a non-empty string with spaces
    valid, errors = validate_node_config(config)
    assert valid is False


def test_node_id_with_special_chars_fails():
    config = {**_valid_base(), "node_id": "object@1"}
    valid, errors = validate_node_config(config)
    assert valid is False
    assert any("letters" in e.lower() for e in errors)


def test_node_id_too_long_fails():
    config = {**_valid_base(), "node_id": "a" * 33}
    valid, errors = validate_node_config(config)
    assert valid is False
    assert any("32 characters" in e for e in errors)


def test_node_id_with_hyphens_passes():
    config = {**_valid_base(), "node_id": "mystery-chapter-1"}
    valid, errors = validate_node_config(config)
    assert valid is True
    assert errors == []


# --- role validation -------------------------------------------------------


def test_invalid_role_fails():
    config = _valid_base()
    config["role"] = "explainer"
    valid, errors = validate_node_config(config)
    assert valid is False
    assert any("whisper" in e and "mystery" in e for e in errors)


def test_missing_role_fails():
    config = _valid_base()
    del config["role"]
    valid, errors = validate_node_config(config)
    assert valid is False


def test_guide_role_passes():
    config = {**_valid_base(), "role": "guide"}
    valid, errors = validate_node_config(config)
    assert valid is True
    assert errors == []


# --- GPIO pin validation ---------------------------------------------------


def test_led_pin_negative_fails():
    config = _valid_base()
    config["gpio"]["led_pin"] = -1
    valid, errors = validate_node_config(config)
    assert valid is False
    assert any("LED pin" in e for e in errors)


def test_led_pin_too_high_fails():
    config = _valid_base()
    config["gpio"]["led_pin"] = 30
    valid, errors = validate_node_config(config)
    assert valid is False
    assert any("27" in e for e in errors)


def test_haptic_pin_negative_fails():
    config = _valid_base()
    config["gpio"]["haptic_pin"] = -5
    valid, errors = validate_node_config(config)
    assert valid is False
    assert any("Haptic motor pin" in e for e in errors)


def test_haptic_pin_too_high_fails():
    config = _valid_base()
    config["gpio"]["haptic_pin"] = 28
    valid, errors = validate_node_config(config)
    assert valid is False
    assert any("Haptic motor pin" in e for e in errors)


def test_pin_collision_fails():
    config = _valid_base()
    config["gpio"]["led_pin"] = 18
    config["gpio"]["haptic_pin"] = 18
    valid, errors = validate_node_config(config)
    assert valid is False
    assert any("same pin" in e for e in errors)


def test_boundary_pins_pass():
    config = _valid_base()
    config["gpio"]["led_pin"] = 0
    config["gpio"]["haptic_pin"] = 27
    valid, errors = validate_node_config(config)
    assert valid is True
    assert errors == []


# --- proximity validation --------------------------------------------------


def test_min_greater_than_max_fails():
    config = _valid_base()
    config["proximity"]["min_mm"] = 1500
    valid, errors = validate_node_config(config)
    assert valid is False
    assert any("larger than the minimum" in e for e in errors)


def test_min_equal_to_max_fails():
    config = _valid_base()
    config["proximity"]["min_mm"] = 1200
    config["proximity"]["max_mm"] = 1200
    valid, errors = validate_node_config(config)
    assert valid is False


def test_min_zero_fails():
    config = _valid_base()
    config["proximity"]["min_mm"] = 0
    valid, errors = validate_node_config(config)
    assert valid is False
    assert any("positive" in e for e in errors)


def test_story_threshold_below_min_fails():
    config = _valid_base()
    config["proximity"]["story_threshold_mm"] = 50
    valid, errors = validate_node_config(config)
    assert valid is False
    assert any("within the sensor range" in e for e in errors)


def test_story_threshold_above_max_fails():
    config = _valid_base()
    config["proximity"]["story_threshold_mm"] = 1500
    valid, errors = validate_node_config(config)
    assert valid is False


def test_hysteresis_negative_fails():
    config = _valid_base()
    config["proximity"]["hysteresis_mm"] = -1
    valid, errors = validate_node_config(config)
    assert valid is False
    assert any("Re-trigger buffer" in e for e in errors)


def test_hysteresis_equal_to_threshold_fails():
    config = _valid_base()
    config["proximity"]["hysteresis_mm"] = 700
    valid, errors = validate_node_config(config)
    assert valid is False
    assert any("smaller than the story trigger" in e for e in errors)


def test_hysteresis_greater_than_threshold_fails():
    config = _valid_base()
    config["proximity"]["hysteresis_mm"] = 800
    valid, errors = validate_node_config(config)
    assert valid is False


# --- audio.volume validation -----------------------------------------------


def test_volume_negative_fails():
    config = _valid_base()
    config["audio"]["volume"] = -0.1
    valid, errors = validate_node_config(config)
    assert valid is False
    assert any("between 0" in e for e in errors)


def test_volume_above_one_fails():
    config = _valid_base()
    config["audio"]["volume"] = 1.5
    valid, errors = validate_node_config(config)
    assert valid is False


def test_boundary_volume_zero_passes():
    config = _valid_base()
    config["audio"]["volume"] = 0.0
    valid, errors = validate_node_config(config)
    assert valid is True
    assert errors == []


def test_boundary_volume_one_passes():
    config = _valid_base()
    config["audio"]["volume"] = 1.0
    valid, errors = validate_node_config(config)
    assert valid is True
    assert errors == []


# --- accessibility.pace validation -----------------------------------------


def test_pace_below_minimum_fails():
    config = _valid_base()
    config["accessibility"]["pace"] = 0.80
    valid, errors = validate_node_config(config)
    assert valid is False
    assert any("0.85x" in e for e in errors)


def test_pace_above_maximum_fails():
    config = _valid_base()
    config["accessibility"]["pace"] = 1.20
    valid, errors = validate_node_config(config)
    assert valid is False
    assert any("1.15x" in e for e in errors)


def test_boundary_pace_085_passes():
    config = _valid_base()
    config["accessibility"]["pace"] = 0.85
    valid, errors = validate_node_config(config)
    assert valid is True
    assert errors == []


def test_boundary_pace_115_passes():
    config = _valid_base()
    config["accessibility"]["pace"] = 1.15
    valid, errors = validate_node_config(config)
    assert valid is True
    assert errors == []


# --- accessibility.repeat validation ---------------------------------------


def test_repeat_negative_fails():
    config = _valid_base()
    config["accessibility"]["repeat"] = -1
    valid, errors = validate_node_config(config)
    assert valid is False
    assert any("0, 1, or 2" in e for e in errors)


def test_repeat_above_two_fails():
    config = _valid_base()
    config["accessibility"]["repeat"] = 3
    valid, errors = validate_node_config(config)
    assert valid is False


def test_boundary_repeat_values_pass():
    for val in [0, 1, 2]:
        config = _valid_base()
        config["accessibility"]["repeat"] = val
        valid, errors = validate_node_config(config)
        assert valid is True, f"repeat={val} should be valid"
        assert errors == []


# --- cross-field: proximity hysteresis vs threshold ------------------------


def test_hysteresis_valid_but_above_threshold_fails():
    config = _valid_base()
    config["proximity"]["story_threshold_mm"] = 200
    config["proximity"]["hysteresis_mm"] = 300
    valid, errors = validate_node_config(config)
    assert valid is False


# --- edge cases ------------------------------------------------------------


def test_boolean_instead_of_int_rejected():
    config = _valid_base()
    config["gpio"]["led_pin"] = True
    valid, errors = validate_node_config(config)
    assert valid is False


def test_string_volume_rejected():
    config = _valid_base()
    config["audio"]["volume"] = "loud"
    valid, errors = validate_node_config(config)
    assert valid is False
