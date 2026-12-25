import sqlite3
from collections.abc import Mapping
from dataclasses import asdict, replace

from hub.db.store import mutation
from hub.services import authoring, cards, clock_state, diagnostics, settings
from hub.services.activity import log_activity
from hub.services.time import Moment
from hub.services.visits import installation

TIME_ZONE_LABELS = {
    "America/Detroit": "Eastern Time",
    "America/New_York": "Eastern Time",
    "America/Chicago": "Central Time",
    "America/Denver": "Mountain Time",
    "America/Phoenix": "Arizona Time",
    "America/Los_Angeles": "Pacific Time",
    "America/Anchorage": "Alaska Time",
    "Pacific/Honolulu": "Hawaii Time",
    "UTC": "UTC",
}


REGIONS = (
    "Africa", "America", "Antarctica", "Asia", "Atlantic", "Australia", "Europe", "Indian",
    "Pacific",
)


def _place(zone: str) -> tuple[str, str]:
    parts = zone.replace("_", " ").split("/")
    return parts[-1], " · ".join(parts[:-1])


def time_zone_label(zone: str) -> str:
    if zone in TIME_ZONE_LABELS:
        return TIME_ZONE_LABELS[zone]
    city, region = _place(zone)
    return f"{city}, {region}" if region else city


def _option(zone: str, label: str, sub: str) -> dict[str, str]:
    return {"value": zone, "label": label, "detail": sub, "find": f"{label} {sub} {zone}"}


def time_zone_options(
    zones: tuple[str, ...], current: str,
) -> list[tuple[str, list[dict[str, str]]]]:
    common = [
        _option(zone, label, _place(zone)[0]) for zone, label in TIME_ZONE_LABELS.items()
        if zone in zones and zone != "UTC"
    ]
    places = sorted(
        (zone for zone in zones
         if zone.split("/")[0] in REGIONS and "/" in zone and zone not in TIME_ZONE_LABELS
         and not zone.rsplit("/", 1)[1].isupper()),
        key=lambda zone: _place(zone),
    )
    if current not in TIME_ZONE_LABELS and current not in places and current in zones:
        places.append(current)
    listed = [_option(zone, *_place(zone)) for zone in places]
    if "UTC" in zones:
        listed.append(_option("UTC", "UTC", "Coordinated Universal Time"))
    return [("Common", common), ("All time zones", listed)]


DEFAULT_FIELDS = {
    "distances": ("notice_mm", "lean_mm", "listen_mm"),
    "volume": ("volume",),
    "light": ("light",),
}


def object_defaults(db: sqlite3.Connection) -> settings.ObjectSettings:
    row = db.execute("SELECT * FROM object_defaults WHERE id=1").fetchone()
    return settings.ObjectSettings(
        row["notice_mm"], row["lean_mm"], row["listen_mm"],
        row["volume"] if row["volume"] is not None else settings.OBJECT_VOLUME_START,
        bool(row["light"]),
    )


def objects_with_own_values(db: sqlite3.Connection) -> list[str]:
    return [row["name"] for row in db.execute(
        "SELECT o.name FROM object o JOIN object_override v ON v.object_id=o.id"
        " WHERE o.story_id=? AND o.role='whisper' AND o.removed_ms IS NULL"
        " AND coalesce(v.notice_mm,v.volume,v.light) IS NOT NULL ORDER BY o.position",
        (installation(db)["story_id"],),
    )]


def _read_defaults(
    before: settings.ObjectSettings, field: str, data: Mapping[str, str],
) -> settings.ObjectSettings:
    if field == "distances":
        notice, lean, listen = authoring.distances_from_form(data)
        return replace(before, notice_mm=notice, lean_mm=lean, listen_mm=listen)
    if field == "volume":
        volume = authoring.checked_volume(data.get("volume"))
        if volume is None:
            raise authoring.FieldError("volume", "Enter volume as a number.")
        return replace(before, volume=volume)
    return replace(before, light=data.get("light") == "on")


def form_values(defaults: settings.ObjectSettings) -> dict[str, str]:
    return {
        "notice_m": f"{defaults.notice_mm / 1000:g}",
        "lean_m": f"{defaults.lean_mm / 1000:g}",
        "listen_cm": f"{defaults.listen_mm / 10:g}",
        "volume": str(defaults.volume),
    }


def change(
    db: sqlite3.Connection, field: str, data: Mapping[str, str], actor: str, now: Moment,
) -> bool:
    with mutation(db):
        if field in DEFAULT_FIELDS:
            before = object_defaults(db)
            after = _read_defaults(before, field, data)
            if before == after:
                return False
            settings.set_defaults(db, after)
            keys = DEFAULT_FIELDS[field]
            old: object = {key: asdict(before)[key] for key in keys}
            new: object = {key: asdict(after)[key] for key in keys}
            if len(keys) == 1:
                old, new = asdict(before)[keys[0]], asdict(after)[keys[0]]
        elif field in ("wifi_name", "paper"):
            state = installation(db)
            value = data.get(field, "").strip()
            if field == "wifi_name":
                if not value:
                    raise ValueError("Enter the network name visitors join.")
                if len(value.encode()) > 32 or any(not char.isprintable() for char in value):
                    raise ValueError("Enter a Wi-Fi network name up to 32 bytes long.")
            elif value not in ("Letter", "A4"):
                raise ValueError("Choose Letter or A4.")
            old, new = state[field], value
            if old == new:
                return False
            db.execute(f"UPDATE installation SET {field}=? WHERE id=1", (value,))
            if field == "wifi_name":
                cards.sync_reminder(db, now)
        else:
            raise ValueError("Choose a System setting.")
        log_activity(db, now.wall_ms, "system_setting_changed",
                     {"setting": field, "from": old, "to": new}, actor)
        return True


def confirm_clock(db: sqlite3.Connection, actor: str, now: Moment) -> None:
    with mutation(db):
        if installation(db)["clock_confirmed"]:
            return
        clock_state.mark_confirmed(db, now.wall_ms)
        diagnostics.signal_issue(db, "clock", "hub", "clock_unconfirmed", "check_today", False, now)
        log_activity(db, now.wall_ms, "clock_confirmed", actor_id=actor)
