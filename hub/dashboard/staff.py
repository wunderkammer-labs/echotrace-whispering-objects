import os
import sqlite3
import time
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from zoneinfo import ZoneInfo

from flask import Flask, Response, g, jsonify, render_template, request

from hub.db.store import connect
from hub.services.generation import Generations
from hub.services.issues import badge, issue_text, open_issues
from hub.services.time import Moment
from hub.services.visits import installation

SESSION_COOKIE = "echotrace_staff_session"
THEME_BY_ACCOUNT = {"default": "default", "high_contrast": "high-contrast"}
LEVEL_LABELS = {"fix_now": "Fix now", "check_today": "Check today", "reminder": "Reminder"}
ICON_BY_LEVEL = {
    "ready": "circle-check",
    "check_today": "triangle-alert",
    "fix_now": "circle-x",
}

NAV = (
    (None, (("dashboard", "Dashboard", "layout-dashboard", "/"),)),
    (
        "Routines",
        (
            ("open-exhibit", "Open Exhibit", "sunrise", "/routines/open-exhibit"),
            ("close-exhibit", "Close Exhibit", "moon", "/routines/close-exhibit"),
        ),
    ),
    (
        "Exhibit",
        (
            ("issues", "Issues", "triangle-alert", "/issues"),
            ("story", "Story", "scroll-text", "/story"),
            ("tokens", "Tokens", "coins", "/tokens"),
            ("visitor-cards", "Visitor Cards", "playing-cards-fan", "/visitor-cards"),
            ("reports", "Reports", "chart-column", "/reports"),
        ),
    ),
    (None, (("system", "System", "settings", "/system"),)),
)


def _clock() -> Moment:
    return Moment(wall_ms=int(time.time() * 1000), mono_ms=0, boot="", confirmed=False)


def _time_of(wall_ms: int, timezone: str) -> str:
    local = datetime.fromtimestamp(wall_ms / 1000, ZoneInfo(timezone))
    hour = local.hour % 12 or 12
    suffix = "am" if local.hour < 12 else "pm"
    return f"{hour}:{local.minute:02d} {suffix}"


def session_digest(cookie: str) -> str:
    return sha256(cookie.encode()).hexdigest()


def _account(db: sqlite3.Connection) -> tuple[str, str] | None:
    cookie = request.cookies.get(SESSION_COOKIE, "")
    if not cookie:
        return None
    row = db.execute(
        """
        SELECT a.full_name, a.theme, s.expires_ms
        FROM staff_session s JOIN staff_account a ON a.id=s.account_id
        WHERE s.digest=? AND a.active=1 AND s.revision=a.revision
        """,
        (session_digest(cookie),),
    ).fetchone()
    if row is None or row["expires_ms"] < _clock().wall_ms:
        return None
    return row["full_name"], row["theme"]


def current_database(state_root: Path) -> Path:
    generations = Generations(state_root)
    return generations.path(generations.selected()) / "hub.db"


def _state(db: sqlite3.Connection) -> dict[str, object]:
    mark = badge(db, _clock())
    tablet = badge(db, _clock(), tablet=True)
    issues = open_issues(db)
    hub = installation(db)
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
        "opened_since": _time_of(opened, hub["timezone"]) if opened else "",
        "closed_since": _time_of(closed, hub["timezone"]) if closed else "",
        "badge": {
            "open": mark.open,
            "level": mark.level,
            "count": mark.count,
            "desktop": mark.text,
            "tablet": tablet.text,
            "state_icon": f"icons/{'sunrise' if mark.open else 'moon'}.svg",
            "health_icon": f"icons/{ICON_BY_LEVEL[mark.level]}.svg",
        },
        "issues": [
            {"key": issue.key, "level": issue.level, "text": issue_text(issue)}
            for issue in issues
        ],
    }


def application(state_root: Path) -> Flask:
    app = Flask(__name__, static_folder="static", template_folder="templates")

    @app.before_request
    def load_state() -> Response | None:
        try:
            if Generations(state_root).journal.exists():
                return Response(status=503)
            db = connect(current_database(state_root), readonly=True)
        except (FileNotFoundError, ValueError):
            return Response(status=503)
        try:
            account = _account(db)
            state = _state(db)
        finally:
            db.close()
        if account is None:
            return Response("Not signed in", status=401)
        g.account = account
        g.state = state
        return None

    @app.context_processor
    def shell_state() -> dict[str, object]:
        return {
            "account": g.account,
            "theme": THEME_BY_ACCOUNT[g.account[1]],
            "nav_main": NAV[:-1],
            "nav_bottom": NAV[-1:],
            "LEVEL_LABELS": LEVEL_LABELS,
            **g.state,
        }

    @app.get("/")
    def dashboard() -> str:
        return render_template("staff/dashboard.html", active="dashboard")

    @app.get("/issues")
    def issues_page() -> str:
        return render_template("staff/issues.html", active="issues")

    @app.get("/api/status")
    def status() -> Response:
        return jsonify({"badge": g.state["badge"], "issues": g.state["issues"]})

    return app


def from_environment() -> Flask:
    return application(Path(os.environ["ECHOTRACE_STATE_ROOT"]))
