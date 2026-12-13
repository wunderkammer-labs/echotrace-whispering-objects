import os
import shutil
import sqlite3
import time
from hashlib import sha256
from pathlib import Path

from flask import Flask, Response, abort, g, jsonify, render_template, request

from hub.dashboard.table_sheets import LIVE_TABLE, TABLE_SHEETS
from hub.db.store import connect
from hub.services.generation import Generations
from hub.services.issue_rows import Context, all_clear, clock, describe, summary
from hub.services.issues import badge, open_issues
from hub.services.time import Moment
from hub.services.visits import installation

SESSION_COOKIE = "echotrace_staff_session"
THEME_BY_ACCOUNT = {"default": "default", "high_contrast": "high-contrast"}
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


def _storage_percent(path: Path) -> int:
    usage = shutil.disk_usage(path)
    return round(usage.used / (usage.used + usage.free) * 100)


def _state(db: sqlite3.Connection, storage: Path) -> dict[str, object]:
    now = _clock()
    mark = badge(db, now)
    tablet = badge(db, now, tablet=True)
    hub = installation(db)
    context = Context(now.wall_ms, hub["timezone"], _storage_percent(storage))
    rows = [describe(db, issue, context) for issue in open_issues(db)]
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
        "opened_since": clock(opened, hub["timezone"]) if opened else "",
        "closed_since": clock(closed, hub["timezone"]) if closed else "",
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
        "issues_summary": summary(rows),
        "all_clear": all_clear(objects),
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
            if account is None:
                return Response("Not signed in", status=401)
            g.account = account
            g.state = _state(db, current_database(state_root).parent)
        finally:
            db.close()
        return None

    @app.context_processor
    def shell_state() -> dict[str, object]:
        return {
            "account": g.account,
            "theme": THEME_BY_ACCOUNT[g.account[1]],
            "nav_main": NAV[:-1],
            "nav_bottom": NAV[-1:],
            **g.state,
        }

    @app.get("/")
    def dashboard() -> str:
        return render_template("staff/dashboard.html", active="dashboard")

    @app.get("/issues")
    def issues_page() -> str:
        return render_template("staff/issues.html", active="issues")

    @app.get("/components/buttons")
    def components_buttons() -> str:
        theme = THEME_BY_ACCOUNT[g.account[1]]
        board_x, board_y = (80, 426) if theme == "high-contrast" else (64, 540)
        return render_template(
            "staff/components_buttons.html",
            theme=theme,
            board_x=board_x,
            board_y=board_y,
        )

    @app.get("/components/quick-actions")
    def components_quick_actions() -> str:
        return render_template(
            "staff/components_quick_actions.html",
            theme=THEME_BY_ACCOUNT[g.account[1]],
        )

    @app.get("/components/tables/<slug>")
    def components_tables(slug: str) -> str:
        cells = TABLE_SHEETS.get(slug)
        if cells is None:
            abort(404)
        return render_template(
            "staff/components_tables.html",
            cells=cells["cells"],
            theme=THEME_BY_ACCOUNT[g.account[1]],
        )

    @app.get("/components/fields")
    def components_fields() -> str:
        return render_template(
            "staff/components_fields.html",
            theme=THEME_BY_ACCOUNT[g.account[1]],
        )

    @app.get("/components/tables/live")
    def components_tables_live() -> str:
        return render_template(
            "staff/components_tables_live.html",
            theme=THEME_BY_ACCOUNT[g.account[1]],
            config=LIVE_TABLE,
        )

    @app.get("/components/dialogs")
    def components_dialogs() -> str:
        return render_template(
            "staff/components_dialogs.html",
            theme=THEME_BY_ACCOUNT[g.account[1]],
        )

    @app.get("/components/toasts")
    def components_toasts() -> str:
        return render_template(
            "staff/components_toasts.html",
            theme=THEME_BY_ACCOUNT[g.account[1]],
        )

    @app.get("/components/selects")
    def components_selects() -> str:
        return render_template(
            "staff/components_selects.html",
            theme=THEME_BY_ACCOUNT[g.account[1]],
        )

    @app.get("/components/chips/<slug>")
    def components_chips(slug: str) -> str:
        if slug not in ("language", "role", "status"):
            abort(404)
        return render_template("staff/components_chips.html", page_name="Chips and tags", slug=slug)

    @app.get("/components/tabs")
    def components_tabs() -> str:
        return render_template(
            "staff/components_tabs.html",
            page_name="Section tabs",
            theme=THEME_BY_ACCOUNT[g.account[1]],
        )

    @app.get("/components/tabs-states")
    def components_tab_states() -> str:
        return render_template(
            "staff/components_tab_states.html",
            page_name="Tab",
            theme=THEME_BY_ACCOUNT[g.account[1]],
        )

    @app.get("/api/status")
    def status() -> Response:
        return jsonify(
            {
                "badge": g.state["badge"],
                "issues_summary": g.state["issues_summary"],
                "issues_html": render_template("staff/issue_list.html"),
            }
        )

    return app


def from_environment() -> Flask:
    return application(Path(os.environ["ECHOTRACE_STATE_ROOT"]))
