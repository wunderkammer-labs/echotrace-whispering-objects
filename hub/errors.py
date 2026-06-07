"""Operational error messages for museum staff-facing responses."""

from __future__ import annotations


OPERATIONAL_ERRORS: dict[str, dict[str, object]] = {
    "config_push_already_in_progress": {
        "message": "This object is already updating. Please wait a moment.",
        "action_url": None,
    },
    "config_push_failed": {
        "message": "The object didn't accept the update. Check it's powered on and try again.",
        "action_url": "/problems",
    },
    "config_push_timeout": {
        "message": "The object isn't responding. Move closer or check if it's powered on.",
        "action_url": "/problems",
    },
    "config_publish_error": {
        "message": "The hub can't send the update right now. Checking connection...",
        "action_url": None,
    },
    "controller_unavailable": {
        "message": "The hub is temporarily unavailable. Refresh and try again.",
        "action_url": "/",
    },
    "unexpected_push_error": {
        "message": "Something went wrong while updating this object. Try again in a moment.",
        "action_url": "/problems",
    },
    "mqtt_disconnected": {
        "message": "The hub can't talk to the objects. Checking connection...",
        "action_url": "/problems",
    },
    "mqtt_missing": {
        "message": "The hub is missing a required component. Reinstall the hub software.",
        "action_url": None,
    },
    "json_required": {
        "message": "Please try that action again.",
        "action_url": None,
    },
    "invalid_action": {
        "message": "This test isn't recognized. Try selecting a different test from the list.",
        "action_url": None,
    },
    "field_required": {
        "message": "Please fill in all required fields before saving.",
        "action_url": None,
    },
    "node_not_found": {
        "message": "This object hasn't been set up yet. Check your story pack configuration.",
        "action_url": "/content",
    },
}


def resolve_operational_error(
    error: Exception,
    node_id: str | None = None,
) -> str:
    """Return a staff-friendly message for an exception.

    If the error carries a known operational key (e.g. ConfigPushError with
    ``key`` as its first argument), that key is looked up in
    ``OPERATIONAL_ERRORS``.  Unknown errors fall back to a generic message.
    """
    if isinstance(error, ConfigPushError):
        key = error.args[0] if error.args else ""
        entry = OPERATIONAL_ERRORS.get(key)
        if entry:
            return str(entry["message"])

    # Fallback for any other exception type or unknown key.
    return "Something went wrong. Please try again in a moment."


class ConfigPushError(RuntimeError):
    """Raised when a configuration push cannot complete.

    The first argument is an operational error *key* that maps to a
    staff-friendly message via ``OPERATIONAL_ERRORS``.  Internal logging
    retains full technical detail for debugging.
    """

    def __init__(
        self,
        key: str,
        status_code: int = 409,
        *,
        node_id: str | None = None,
    ) -> None:
        super().__init__(key)
        self.status_code = status_code
        self.node_id = node_id
