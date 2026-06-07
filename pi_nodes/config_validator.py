"""Validate node configuration dictionaries before pushing to hardware."""

from __future__ import annotations


def validate_node_config(data: dict) -> tuple[bool, list[str]]:
    """Validate a node config dictionary against the expected schema.

    Returns ``(True, [])`` on success or ``(False, [error_messages])`` on failure.
    All error messages are written in operational language for museum staff.
    """
    errors: list[str] = []

    # --- node_id -----------------------------------------------------------
    node_id = data.get("node_id")
    if not isinstance(node_id, str) or not node_id.strip():
        errors.append("A name is required for this object.")
    else:
        import re
        if len(node_id) > 32:
            errors.append(
                "Object name can only use letters, numbers, and hyphens, up to 32 characters."
            )
        elif not re.fullmatch(r"[A-Za-z0-9\-]+", node_id):
            errors.append(
                "Object name can only use letters, numbers, and hyphens, up to 32 characters."
            )

    # --- role --------------------------------------------------------------
    role = data.get("role")
    if role not in ("whisper", "mystery", "guide"):
        errors.append(
            "Object role must be whisper, mystery, or guide."
        )

    # --- gpio --------------------------------------------------------------
    gpio = data.get("gpio")
    led_pin: object | None = None
    haptic_pin: object | None = None

    if isinstance(gpio, dict):
        raw_led = gpio.get("led_pin")
        if raw_led is not None:
            if isinstance(raw_led, bool) or not isinstance(raw_led, int):
                errors.append(
                    "LED pin number should be between 0 and 27."
                )
            elif raw_led < 0 or raw_led > 27:
                errors.append(
                    f"LED pin {raw_led} is invalid. Use a BCM pin number between 0 and 27."
                )
            else:
                led_pin = raw_led

        raw_haptic = gpio.get("haptic_pin")
        if raw_haptic is not None:
            if isinstance(raw_haptic, bool) or not isinstance(raw_haptic, int):
                errors.append(
                    "Haptic motor pin number should be between 0 and 27."
                )
            elif raw_haptic < 0 or raw_haptic > 27:
                errors.append(
                    f"Haptic motor pin {raw_haptic} is invalid. Use a BCM pin number between 0 and 27."
                )
            else:
                haptic_pin = raw_haptic

        if led_pin is not None and haptic_pin is not None and led_pin == haptic_pin:
            errors.append(
                "LED and haptic motor cannot use the same pin."
            )

    # --- proximity ---------------------------------------------------------
    prox = data.get("proximity")
    min_mm: object | None = None
    max_mm: object | None = None
    story_threshold_mm: object | None = None
    hysteresis_mm: object | None = None

    if isinstance(prox, dict):
        raw_min = prox.get("min_mm")
        if raw_min is not None:
            if isinstance(raw_min, bool) or not isinstance(raw_min, int):
                errors.append(
                    "Minimum distance should be a positive number."
                )
            elif raw_min <= 0:
                errors.append(
                    "Minimum distance should be a positive number."
                )
            else:
                min_mm = raw_min

        raw_max = prox.get("max_mm")
        if raw_max is not None:
            if isinstance(raw_max, bool) or not isinstance(raw_max, int):
                errors.append(
                    "Maximum distance should be a positive number."
                )
            elif raw_max <= 0:
                errors.append(
                    "Maximum distance should be a positive number."
                )
            else:
                max_mm = raw_max

        # min < max cross-field check (only if both are valid ints)
        if isinstance(min_mm, int) and isinstance(max_mm, int):
            if min_mm >= max_mm:
                errors.append(
                    "Maximum distance should be larger than the minimum distance."
                )

        raw_threshold = prox.get("story_threshold_mm")
        if raw_threshold is not None:
            if isinstance(raw_threshold, bool) or not isinstance(raw_threshold, int):
                errors.append(
                    "Story trigger distance should be within the sensor range."
                )
            elif raw_threshold <= 0:
                errors.append(
                    "Story trigger distance should be within the sensor range."
                )
            else:
                story_threshold_mm = raw_threshold

        raw_hysteresis = prox.get("hysteresis_mm")
        if raw_hysteresis is not None:
            if isinstance(raw_hysteresis, bool) or not isinstance(raw_hysteresis, int):
                errors.append(
                    "Re-trigger buffer should be smaller than the story trigger distance."
                )
            elif raw_hysteresis < 0:
                errors.append(
                    "Re-trigger buffer should be smaller than the story trigger distance."
                )
            else:
                hysteresis_mm = raw_hysteresis

        # Cross-field: threshold between min and max
        if (
            isinstance(story_threshold_mm, int)
            and isinstance(min_mm, int)
            and isinstance(max_mm, int)
        ):
            if not (min_mm < story_threshold_mm <= max_mm):
                errors.append(
                    "Story trigger distance should be within the sensor range."
                )

        # Cross-field: hysteresis less than threshold
        if (
            isinstance(hysteresis_mm, int)
            and isinstance(story_threshold_mm, int)
        ):
            if hysteresis_mm >= story_threshold_mm:
                errors.append(
                    "Re-trigger buffer should be smaller than the story trigger distance."
                )

    # --- audio -------------------------------------------------------------
    audio = data.get("audio")
    if isinstance(audio, dict):
        raw_volume = audio.get("volume")
        if raw_volume is not None:
            try:
                volume = float(raw_volume)
            except (TypeError, ValueError):
                errors.append(
                    "Volume should be between 0 (silent) and 1 (full volume)."
                )
            else:
                if volume < 0.0 or volume > 1.0:
                    errors.append(
                        "Volume should be between 0 (silent) and 1 (full volume)."
                    )

    # --- accessibility -----------------------------------------------------
    a11y = data.get("accessibility")
    if isinstance(a11y, dict):
        raw_pace = a11y.get("pace")
        if raw_pace is not None:
            try:
                pace = float(raw_pace)
            except (TypeError, ValueError):
                errors.append(
                    "Playback speed should be between 0.85x and 1.15x."
                )
            else:
                if pace < 0.85 or pace > 1.15:
                    errors.append(
                        "Playback speed should be between 0.85x and 1.15x."
                    )

        raw_repeat = a11y.get("repeat")
        if raw_repeat is not None:
            if isinstance(raw_repeat, bool) or not isinstance(raw_repeat, int):
                errors.append(
                    "Repeat count should be 0, 1, or 2."
                )
            elif raw_repeat < 0 or raw_repeat > 2:
                errors.append(
                    "Repeat count should be 0, 1, or 2."
                )

    if errors:
        return (False, errors)
    return (True, [])
