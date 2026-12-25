import os
import secrets
import shutil
import sqlite3
import time
from datetime import timedelta
from functools import lru_cache
from pathlib import Path
from typing import cast
from urllib.parse import quote
from zoneinfo import available_timezones

from flask import abort, current_app, g, redirect, request
from werkzeug import Response

from hub.db.store import mutation
from hub.services import (
    recovery_media,
    sessions,
)
from hub.services.activity import log_activity
from hub.services.generation import Generations
from hub.services.issue_rows import Context, all_clear, clock, describe, summary_counts
from hub.services.issues import badge_for, issue_totals, open_issues
from hub.services.time import Moment, local_moment
from hub.services.visits import installation

SESSION_COOKIE = "__Host-echotrace_staff_session"
CSRF_COOKIE = "__Host-echotrace_staff_csrf"
RETURNING_COOKIE = "__Host-echotrace_staff_returning"
TOAST_COOKIE = "__Host-echotrace_staff_toast"
TOAST_TONES = ("success", "info", "error")
ADMINISTRATOR_PATHS = (
    "/system/accounts", "/system/settings/", "/system/backup", "/system/activity",
    "/system/restore", "/system/update", "/system/waiting-objects/",
    "/system/recovery-stick", "/setup-recovery", "/api/system/backup/",
)
ADMINISTRATORS_ONLY = "Only administrators can open that page."
SETUP_PATHS = (
    "/setup", "/setup/restore", "/setup/restore/confirm", "/setup/certificate",
    "/setup/upload-failed",
)
THEME_BY_ACCOUNT = {"default": "default", "high_contrast": "high-contrast"}
ROLE_LABEL = {"administrator": "Administrator", "staff": "Staff"}
ICON_BY_LEVEL = {
    "ready": "circle-check",
    "check_today": "triangle-alert",
    "fix_now": "circle-x",
}


def _state_root() -> Path:
    return cast(Path, current_app.config["ECHOTRACE_STATE_ROOT"])


def staff_clock() -> Moment:
    return Moment(wall_ms=int(time.time() * 1000), mono_ms=0, boot="", confirmed=False)


def session_digest(cookie: str) -> str:
    return sessions.digest_of(cookie)


def client_address() -> str:
    return request.headers.get("X-Echotrace-Address") or request.remote_addr or ""


def current_database(state_root: Path) -> Path:
    generations = Generations(state_root)
    return generations.path(generations.selected()) / "hub.db"


def _storage_percent(path: Path) -> int:
    usage = shutil.disk_usage(path)
    return round(usage.used / (usage.used + usage.free) * 100)


def _state(db: sqlite3.Connection, storage: Path, *, is_staff: bool) -> dict[str, object]:
    now = staff_clock()
    hub = installation(db)
    totals = issue_totals(db)
    opened_now = bool(hub["is_open"])
    mark = badge_for(db, opened_now, totals)
    tablet = badge_for(db, opened_now, totals, tablet=True)
    reminders = totals.get("reminder", 0)
    count = totals.get("fix_now", 0) + totals.get("check_today", 0) + reminders
    dashboard_request = request.path == "/" or (
        request.path == "/api/status"
        and "page" not in request.args and "issue" not in request.args
    )
    issues_request = request.path == "/issues" or (
        request.path == "/api/status" and not dashboard_request
    )
    page_size = 10
    page = 1
    target = request.args.get("issue")
    if issues_request:
        page = request.args.get("page", 1, type=int) or 1
        if target:
            page = _issue_page(db, target, page_size)
        page = max(1, min(page, (count + page_size - 1) // page_size))
    offset = (page - 1) * page_size
    rows = []
    if dashboard_request or issues_request:
        context = Context(
            now.wall_ms, hub["timezone"], _storage_percent(storage), is_staff,
            hub_settings_available=True,
        )
        issues = (
            open_issues(db, limit=-1)
            if dashboard_request
            else open_issues(db, limit=page_size, offset=offset)
        )
        rows = [describe(db, issue, context) for issue in issues]
    objects = db.execute(
        "SELECT count(*) FROM object WHERE story_id=? AND removed_ms IS NULL",
        (hub["story_id"],),
    ).fetchone()[0]
    story = db.execute(
        "SELECT name FROM story WHERE id=?", (hub["story_id"],),
    ).fetchone()
    session = db.execute(
        "SELECT opened_ms, closed_ms FROM exhibit_session"
        " WHERE story_id=? ORDER BY opened_ms DESC LIMIT 1",
        (hub["story_id"],),
    ).fetchone()
    opened = session["opened_ms"] if session else None
    closed = session["closed_ms"] if session else None
    return {
        "story_name": story["name"] if story else "",
        "open": mark.open,
        "opened_since": _since(opened, now.wall_ms, hub["timezone"]) if opened else "",
        "closed_since": _since(closed, now.wall_ms, hub["timezone"]) if closed else "",
        "badge": {
            "open": mark.open,
            "level": mark.level,
            "count": mark.count,
            "desktop": mark.text,
            "tablet": tablet.text,
            "state_icon": f"icons/{'sunrise' if mark.open else 'moon'}.svg",
            "health_icon": f"icons/{ICON_BY_LEVEL[mark.level]}.svg",
        },
        "issue_rows": rows,
        "issues_summary": summary_counts(count - reminders, reminders),
        "issue_page": page,
        "issue_start": offset + 1,
        "issue_end": offset + len(rows),
        "issue_total": count,
        "issue_paging": issues_request,
        "all_clear": all_clear(objects, bool(hub["is_open"])),
        "story_has_objects": objects > 0,
        "has_story": story is not None,
    }


def _since(wall_ms: int, now_ms: int, timezone: str) -> str:
    day = local_moment(wall_ms, timezone).date()
    today = local_moment(now_ms, timezone).date()
    when = clock(wall_ms, timezone)
    if day == today:
        return when
    if day == today - timedelta(days=1):
        return f"{when} yesterday"
    return f"{day:%B} {day.day}, {day.year}, {when}"


def _joined_names(names: list[str]) -> str:
    if len(names) < 2:
        return " ".join(names)
    return f"{', '.join(names[:-1])} or {names[-1]}"


def _issue_page(db: sqlite3.Connection, target: str, page_size: int) -> int:
    row = db.execute(
        "WITH ranked AS (SELECT a.key,row_number() OVER (ORDER BY"
        " CASE f.level WHEN 'fix_now' THEN 0 WHEN 'check_today' THEN 1 ELSE 2 END,"
        " f.raised_ms,a.key) AS position FROM active_issue a JOIN issue_fact f ON f.id=a.fact_id)"
        " SELECT position FROM ranked WHERE key=?", (target,),
    ).fetchone()
    return 1 if row is None else (int(row[0]) - 1) // page_size + 1


def _set_cookie(response: Response, name: str, value: str, *, max_age: int | None = None) -> None:
    response.set_cookie(
        name, value, max_age=max_age, httponly=True, secure=True, samesite="Lax", path="/"
    )


def _clear_cookie(response: Response, name: str) -> None:
    response.delete_cookie(name, path="/", secure=True, httponly=True, samesite="Lax")


def _session_cookie(response: Response, cookie: str, *, persistent: bool = False) -> None:
    _set_cookie(
        response,
        SESSION_COOKIE,
        cookie,
        max_age=sessions.ABSOLUTE_MS // 1000 if persistent else None,
    )


def _session_value() -> str:
    values = request.cookies.getlist(SESSION_COOKIE)
    return values[0] if len(values) == 1 else ""


def _csrf_token() -> tuple[str, bool]:
    token = request.cookies.get(CSRF_COOKIE, "")
    if not token:
        return secrets.token_urlsafe(32), True
    return token, False


def _forgery_refusal(row: sqlite3.Row | None) -> Response | None:
    if request.method != "POST":
        return None
    token = request.form.get("csrf", "").encode()
    expected = (sessions.csrf_of(row) if row else request.cookies.get(CSRF_COOKIE, "")).encode()
    if token and secrets.compare_digest(token, expected):
        return None
    return Response("CSRF token missing.", status=403)


def _set_toast(response: Response, message: str, tone: str = "success") -> None:
    g.toast = (tone, message)
    _set_cookie(response, TOAST_COOKIE, quote(f"{tone}|{message}"), max_age=60)


def redirect_with_toast(location: str, message: str, tone: str = "success") -> Response:
    response = redirect(location)
    _set_toast(response, message, tone)
    return response


@lru_cache(maxsize=1)
def _time_zones() -> tuple[str, ...]:
    return tuple(sorted(available_timezones()))


def _object_record(object_id: str) -> sqlite3.Row:
    row = g.db.execute(
        "SELECT * FROM object WHERE id=? AND story_id=? AND removed_ms IS NULL",
        (object_id, installation(g.db)["story_id"]),
    ).fetchone()
    if row is None:
        abort(404)
    return cast(sqlite3.Row, row)


def _generation_root() -> Path:
    return cast(Path, g.generation_root)


def _assets_root() -> Path:
    return _generation_root() / "assets"


def _import_hosts() -> frozenset[str]:
    return frozenset(
        host.strip().lower()
        for host in os.environ.get("ECHOTRACE_IMPORT_PRIVATE_HOSTS", "").split(",")
        if host.strip()
    )


def _published_languages(db: sqlite3.Connection) -> list[dict[str, str]]:
    return [
        {"id": row["id"], "name": row["name"]}
        for row in db.execute(
            "SELECT id, name FROM language WHERE story_id=? AND published=1 ORDER BY name",
            (installation(db)["story_id"],),
        )
    ]


def write_recovery_stick() -> str:
    passphrase = request.form.get("passphrase", "")
    if passphrase != request.form.get("repeat_passphrase"):
        return "Enter the same passphrase both times."
    error = recovery_media.passphrase_error(passphrase)
    if not error:
        error = recovery_media.request("recovery", passphrase=passphrase)
    if not error:
        now = staff_clock()
        with mutation(g.db):
            log_activity(g.db, now.wall_ms, "recovery_stick_written", actor_id=g.account["id"])
            recovery_media.sync_issues(g.db, _state_root(), now)
    return error


def _story_name(db: sqlite3.Connection) -> str:
    try:
        hub = installation(db)
    except ValueError:
        return ""
    row = db.execute("SELECT name FROM story WHERE id=?", (hub["story_id"],)).fetchone()
    return row["name"] if row else ""


def _expired_username(db: sqlite3.Connection, cookie: str, now: int) -> str:
    if not cookie:
        return ""
    row = db.execute(
        "SELECT a.username, s.expires_ms, s.last_activity_ms, s.persistent"
        " FROM staff_session s JOIN staff_account a ON a.id=s.account_id"
        " WHERE s.digest=? AND a.active=1",
        (sessions.digest_of(cookie),),
    ).fetchone()
    if row is None:
        return ""
    limit = (
        row["expires_ms"]
        if row["persistent"]
        else row["last_activity_ms"] + sessions.IDLE_MS
    )
    return row["username"] if now > limit else ""
