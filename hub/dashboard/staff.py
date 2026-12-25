from contextlib import ExitStack
from pathlib import Path
from urllib.parse import unquote

from flask import Flask, g, jsonify, redirect, render_template, request
from jinja2 import ChoiceLoader, FileSystemLoader
from werkzeug import Response

from hub.dashboard import web_records
from hub.dashboard.auth import auth_bp
from hub.dashboard.cards import cards_bp
from hub.dashboard.common import (
    ADMINISTRATOR_PATHS,
    ADMINISTRATORS_ONLY,
    RETURNING_COOKIE,
    ROLE_LABEL,
    SETUP_PATHS,
    THEME_BY_ACCOUNT,
    TOAST_COOKIE,
    TOAST_TONES,
    _assets_root,
    _clear_cookie,
    _expired_username,
    _forgery_refusal,
    _generation_root,
    _session_value,
    _set_cookie,
    _state,
    _story_name,
    redirect_with_toast,
    staff_clock,
)
from hub.dashboard.dashboard import dashboard_bp
from hub.dashboard.objects import objects_bp
from hub.dashboard.reports import reports_bp
from hub.dashboard.story import story_bp
from hub.dashboard.system import system_bp
from hub.dashboard.tokens import tokens_bp
from hub.dashboard.web_records import note
from hub.db.store import connect
from hub.services import (
    accounts,
    restore_queue,
    sessions,
    staging,
)
from hub.services.generation import Generations
from hub.services.retirement_jobs import RetirementJobs
from hub.services.visits import installation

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


def application(state_root: Path) -> Flask:
    app = Flask(__name__, static_folder="static", template_folder="templates")
    visitor_loader = FileSystemLoader(
        str(Path(__file__).resolve().parents[1] / "visitor" / "templates")
    )
    current_loader = app.jinja_env.loader
    app.jinja_env.loader = (
        visitor_loader if current_loader is None else ChoiceLoader([current_loader, visitor_loader])
    )
    app.config["MAX_FORM_MEMORY_SIZE"] = 2 * 1024 * 1024
    app.config["ECHOTRACE_STATE_ROOT"] = state_root

    @app.before_request
    def load_state() -> Response | tuple[Response, int] | None:
        if request.path.startswith(("/static/", "/hub-restarting/")):
            return None
        pending = restore_queue.pending(state_root).exists()
        pending_system = pending and request.method == "GET" and request.path == "/system"
        if pending and not pending_system:
            if request.method == "GET" and not request.path.startswith("/api/"):
                active = restore_queue.active(state_root)
                if active is not None:
                    return redirect(f"/hub-restarting/{active}")
            return Response(status=503)
        scope = ExitStack()
        g.maintenance_scope = scope
        g.pending_system = pending_system
        try:
            generations = Generations(state_root)
            if not pending_system:
                scope.enter_context(generations.maintenance(shared=True))
                if generations.journal.exists():
                    return Response(status=503)
            g.generation_root = generations.path(generations.selected())
            db = connect(g.generation_root / "hub.db", readonly=pending_system)
        except (BlockingIOError, FileNotFoundError, ValueError) as error:
            note(error)
            return Response(status=503)
        g.db = db
        if not pending_system and not g.get("swept_staged"):
            staging.sweep_expired(db, _assets_root(), staff_clock())
            g.swept_staged = True
        now = staff_clock().wall_ms
        g.staff_wall_ms = now
        path = request.path
        if accounts.account_count(db) == 0:
            if path not in SETUP_PATHS:
                return redirect("/setup")
            return _forgery_refusal(None)
        if path in SETUP_PATHS:
            return redirect("/")
        g.story_name = _story_name(db)
        cookie = _session_value()
        expired = _expired_username(db, cookie, now)
        row = sessions.signed_in(db, cookie, now)
        g.account = row
        if row is None:
            if path.startswith("/api/"):
                return jsonify({"error": "not signed in"}), 401
            if path == "/login":
                return _forgery_refusal(None)
            response = redirect("/login?reason=expired" if expired else "/login")
            if expired:
                _set_cookie(response, RETURNING_COOKIE, expired, max_age=300)
            return response
        if row["temporary_password"] and path != "/choose-password":
            return redirect("/choose-password")
        if row["role"] != "administrator" and path.startswith(ADMINISTRATOR_PATHS):
            if request.method != "GET":
                return Response(ADMINISTRATORS_ONLY, status=403)
            return redirect_with_toast("/", ADMINISTRATORS_ONLY)
        refusal = _forgery_refusal(row)
        if refusal is not None:
            return refusal
        if path.startswith("/story/") and installation(db)["story_id"] is None:
            return redirect("/story")
        g.state = _state(db, _generation_root(), is_staff=row["role"] == "staff")
        retirement_check = path.startswith("/story/start-new/status/")
        if request.method == "GET" and not path.startswith("/api/") and not retirement_check:
            if not g.get("pending_system"):
                sessions.touch(db, cookie, now)
        return None

    @app.teardown_request
    def close_db(_error: BaseException | None) -> None:
        db = g.pop("db", None)
        try:
            if db is not None:
                db.close()
        finally:
            scope = g.pop("maintenance_scope", None)
            if scope is not None:
                scope.close()

    @app.errorhandler(404)
    def not_found(_error: object) -> Response | tuple[str, int]:
        if request.path.startswith("/api/"):
            return Response('{"error":"Not found"}', status=404, mimetype="application/json")
        if getattr(g, "account", None) is None:
            return Response("Not found", status=404)
        return render_template("staff/not_found.html", active=None), 404

    @app.context_processor
    def shell_state() -> dict[str, object]:
        row = g.get("account")
        theme = THEME_BY_ACCOUNT[row["theme"]] if row else "default"
        toasts: list[tuple[str, str]] = []
        waiting = request.cookies.get(TOAST_COOKIE)
        if row and waiting:
            tone, _, message = unquote(waiting).partition("|")
            toasts.append((message, tone if tone in TOAST_TONES else "success"))
            g.toast_shown = True
        return {
            "account": row,
            "theme": theme,
            "role_label": ROLE_LABEL[row["role"]] if row else "",
            "theme_icon": (
                "icons/sun.svg" if theme == "high-contrast" else "icons/contrast.svg"
            ),
            "theme_label": (
                "Light mode" if theme == "high-contrast" else "High contrast dark mode"
            ),
            "story_name": g.get("story_name", ""),
            "nav_main": NAV[:-1],
            "nav_bottom": NAV[-1:],
            "toasts": toasts,
            **(g.get("state") or {}),
        }

    @app.after_request
    def harden_browser_handling(response: Response) -> Response:
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @app.after_request
    def forget_shown_toast(response: Response) -> Response:
        if g.get("toast_shown"):
            _clear_cookie(response, TOAST_COOKIE)
        return response

    web_records.watch(app)
    app.register_blueprint(web_records.browser_bp)
    app.extensions["retirement_jobs"] = RetirementJobs()
    app.register_blueprint(story_bp)
    app.register_blueprint(reports_bp)

    app.register_blueprint(auth_bp)
    app.register_blueprint(system_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(tokens_bp)
    app.register_blueprint(objects_bp)
    app.register_blueprint(cards_bp)
    return app
