import socket
import sqlite3
from collections.abc import Callable, Mapping
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

from hub.db.store import mutation
from hub.local_control import read_packet, write_packet
from hub.services.activity import log_activity
from hub.services.clock_state import mark_confirmed
from hub.services.diagnostics import signal_issue
from hub.services.time import Moment
from hub.services.visits import installation
from shared.recover import MAX_UTC_MS, MIN_UTC_MS

SOCKET = Path("/run/echotrace-core/system-clock.sock")
LOCALTIME = Path("/etc/localtime")
CLOCK_FIELDS = frozenset({"timezone", "date", "time", "browser_ms"})
DATE_FORMS = ("%B %d %Y", "%b %d %Y", "%Y-%m-%d")
TIME_FORMS = ("%I:%M %p", "%I:%M%p", "%H:%M")


def change(
    db: sqlite3.Connection, data: Mapping[str, object], actor: str, now: Moment,
    online: bool, set_wall: Callable[[int], None],
) -> None:
    zone_name = str(data.get("timezone", ""))
    if len(zone_name) > 120:
        raise ValueError("Choose a time zone.")
    try:
        zone = ZoneInfo(zone_name)
    except (ValueError, ZoneInfoNotFoundError) as error:
        raise ValueError("Choose a time zone.") from error
    with mutation(db):
        state = installation(db)
        if state["is_open"]:
            raise ValueError("Close the exhibit to change the date and time.")
        value = now.wall_ms if online else _timestamp(data, zone)
        if not online:
            set_wall(value)
            db.execute("UPDATE installation SET last_confirmed_ms=NULL WHERE id=1")
            mark_confirmed(db, value)
            corrected = Moment(value, now.mono_ms, now.boot, True)
            signal_issue(db, "clock", "hub", "clock_unconfirmed", "check_today", False, corrected)
        db.execute("UPDATE installation SET timezone=? WHERE id=1", (zone_name,))
        log_activity(db, value, "clock_changed", {
            "old_time_ms": now.wall_ms, "new_time_ms": value,
            "old_zone": state["timezone"], "new_zone": zone_name,
        }, actor)


def system_zone(localtime: Path | None = None) -> str:
    try:
        target = str((localtime or LOCALTIME).readlink())
    except OSError:
        return ""
    _, marker, name = target.partition("zoneinfo/")
    if not marker or name not in available_timezones():
        return ""
    return name


def adopt_system_zone(db: sqlite3.Connection, localtime: Path | None = None) -> None:
    zone_name = system_zone(localtime)
    if zone_name:
        db.execute(
            "UPDATE installation SET timezone=? WHERE id=1 AND timezone='UTC'", (zone_name,),
        )


def _typed(text: object, forms: tuple[str, ...]) -> datetime:
    words = " ".join(str(text or "").replace(",", " ").replace(".", "").split())
    for form in forms:
        try:
            return datetime.strptime(words, form)
        except ValueError:
            continue
    raise ValueError("Choose a valid date and time in the museum time zone.")


def _timestamp(data: Mapping[str, object], zone: ZoneInfo) -> int:
    try:
        day = _typed(data.get("date"), DATE_FORMS)
        local = datetime.combine(day, _typed(data.get("time"), TIME_FORMS).time())
        candidates = {local.replace(tzinfo=zone, fold=fold).timestamp() for fold in (0, 1)}
        matching = {
            candidate for candidate in candidates
            if datetime.fromtimestamp(candidate, zone).replace(tzinfo=None) == local
        }
        raw_browser = str(data.get("browser_ms", ""))
        if raw_browser:
            browser = int(raw_browser)
            selected = datetime.fromtimestamp(browser / 1000, zone).replace(tzinfo=None)
            if selected.replace(second=0, microsecond=0) != local:
                raise ValueError
            value = browser
        elif len(matching) == 1:
            value = int(matching.pop() * 1000)
        elif not matching:
            raise ValueError("That time is skipped when the clocks change.")
        else:
            raise ValueError("That time occurs twice. Choose a different time.")
        if MIN_UTC_MS <= value < MAX_UTC_MS:
            return value
    except (OverflowError, OSError):
        pass
    except ValueError as error:
        if str(error).startswith("That time"):
            raise
    raise ValueError("Choose a valid date and time in the museum time zone.")


def request(data: Mapping[str, str], actor: str) -> None:
    payload = {key: data[key][:120] for key in CLOCK_FIELDS if key in data}
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(10)
            client.connect(str(SOCKET))
            with client.makefile("rwb") as stream:
                write_packet(stream, {"actor": actor, "settings": payload})
                response = read_packet(stream)
    except (OSError, ValueError) as error:
        raise ValueError(
            "The hub couldn’t change its clock. Try again, or restart the hub."
        ) from error
    if response.get("ok") is not True:
        message = response.get("error", "")
        raise ValueError(message if isinstance(message, str) and message else "The hub refused.")
