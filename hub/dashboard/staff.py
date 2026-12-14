import secrets
import shutil
import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote, unquote
from uuid import uuid4
from zoneinfo import ZoneInfo

from flask import Flask, abort, g, jsonify, redirect, render_template, request
from werkzeug import Response

from hub.db.store import connect, mutation
from hub.services import accounts, pairing, sessions
from hub.services.activity import log_activity
from hub.services.generation import Generations
from hub.services.issue_rows import Context, all_clear, clock, describe, summary
from hub.services.issues import badge, open_issues
from hub.services.restore import (
    RESTORE_FAILED_MESSAGE,
    RestoreRefused,
    inspect_backup,
    refused_message,
)
from hub.services.time import Moment
from hub.services.tokens import TokenError, Tokens
from hub.services.visits import installation

SESSION_COOKIE = "__Host-echotrace_staff_session"
CSRF_COOKIE = "__Host-echotrace_staff_csrf"
RETURNING_COOKIE = "__Host-echotrace_staff_returning"
TOAST_COOKIE = "__Host-echotrace_staff_toast"
TOAST_TONES = ("success", "info", "error")
ACCOUNT_FIELDS = ("full_name", "email", "role", "password")
ADMINISTRATOR_PATHS = ("/system/accounts",)
ADMINISTRATORS_ONLY = "Only administrators can open that page."
SETUP_PATHS = ("/setup", "/setup/restore", "/setup/restore/confirm")
THEME_BY_ACCOUNT = {"default": "default", "high_contrast": "high-contrast"}
ROLE_LABEL = {"administrator": "Administrator", "staff": "Staff"}
ICON_BY_LEVEL = {
    "ready": "circle-check",
    "check_today": "triangle-alert",
    "fix_now": "circle-x",
}

LOGIN_MISMATCH = "That username and password don’t match. Check them and try again."
NOT_CURRENT_PASSWORD = "That isn’t your current password."
SAME_PASSWORD_TWICE = "Type the same password twice."
YOUR_CHANGES_SAVED = "Your changes are saved."
LOGIN_DEACTIVATED = "This account is deactivated. Ask an administrator to restore it."
LOGGED_OUT_TITLE = "You were logged out"
LOGGED_OUT_BODY = (
    "Nothing happened for 30 minutes, so the dashboard logged you out. Log in to carry on."
)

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
    return sessions.digest_of(cookie)


def _client_address() -> str:
    return request.headers.get("X-Echotrace-Address") or request.remote_addr or ""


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
        "story_has_objects": objects > 0,
        "has_story": story is not None,
    }


def _joined_names(names: list[str]) -> str:
    if len(names) < 2:
        return " ".join(names)
    return f"{', '.join(names[:-1])} or {names[-1]}"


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


def _login_day(wall_ms: int, now_ms: int, timezone: str) -> tuple[str, str]:
    zone = ZoneInfo(timezone)
    day = datetime.fromtimestamp(wall_ms / 1000, zone).date()
    today = datetime.fromtimestamp(now_ms / 1000, zone).date()
    if day == today:
        return "Today", clock(wall_ms, timezone)
    if day == today - timedelta(days=1):
        return "Yesterday", clock(wall_ms, timezone)
    if today - timedelta(days=6) <= day < today:
        return day.strftime("%A"), clock(wall_ms, timezone)
    return "", f"{day.strftime('%B')} {day.day}, {day.year}"


def _last_login(wall_ms: int | None, now_ms: int, timezone: str) -> str:
    if wall_ms is None:
        return "Not yet"
    day, when = _login_day(wall_ms, now_ms, timezone)
    return f"{day}, {when}" if day else when


def _account_summary(person: sqlite3.Row, db: sqlite3.Connection) -> str:
    role = f"{ROLE_LABEL[person['role']]} account."
    if not person["active"]:
        return f"{role} Deactivated."
    if person["last_login_ms"] is None:
        return f"{role} Not logged in yet."
    day, when = _login_day(
        person["last_login_ms"], _clock().wall_ms, installation(db)["timezone"]
    )
    if not day:
        return f"{role} Last login {when}."
    named = day.lower() if day in ("Today", "Yesterday") else day
    return f"{role} Last login {named} at {when}."


def _last_login_sort(person: dict[str, object], you: str, now: int) -> str:
    if not person["active"]:
        return ""
    if person["id"] == you:
        return str(now)
    return "" if person["last_login_ms"] is None else str(person["last_login_ms"])


def _staff_accounts(db: sqlite3.Connection, you: str) -> list[dict[str, object]]:
    now = _clock().wall_ms
    timezone = installation(db)["timezone"]
    return [
        {
            **person,
            "role_label": ROLE_LABEL[person["role"]],
            "last_login": "Now (you)"
            if person["id"] == you
            else _last_login(person["last_login_ms"], now, timezone),
            "last_login_sort": _last_login_sort(person, you, now),
        }
        for person in accounts.listed_accounts(db)
    ]


def _set_toast(response: Response, message: str, tone: str = "success") -> None:
    _set_cookie(response, TOAST_COOKIE, quote(f"{tone}|{message}"), max_age=60)


def _redirect_with_toast(location: str, message: str, tone: str = "success") -> Response:
    response = redirect(location)
    _set_toast(response, message, tone)
    return response


def _local_path(target: str) -> str:
    if target.startswith("/") and not target.startswith(("//", "/\\")):
        return target
    return "/"


def application(state_root: Path) -> Flask:
    app = Flask(__name__, static_folder="static", template_folder="templates")

    @app.before_request
    def load_state() -> Response | tuple[Response, int] | None:
        try:
            if Generations(state_root).journal.exists():
                return Response(status=503)
            db = connect(current_database(state_root))
        except (FileNotFoundError, ValueError):
            return Response(status=503)
        g.db = db
        now = _clock().wall_ms
        path = request.path
        if path.startswith("/static"):
            return None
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
            return _redirect_with_toast("/", ADMINISTRATORS_ONLY)
        refusal = _forgery_refusal(row)
        if refusal is not None:
            return refusal
        g.state = _state(db, current_database(state_root).parent)
        if request.method == "GET" and not path.startswith("/api/"):
            sessions.touch(db, cookie, now)
        return None

    @app.teardown_request
    def close_db(_error: BaseException | None) -> None:
        db = g.pop("db", None)
        if db is not None:
            db.close()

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
    def forget_shown_toast(response: Response) -> Response:
        if g.get("toast_shown"):
            _clear_cookie(response, TOAST_COOKIE)
        return response

    @app.get("/")
    def dashboard() -> str:
        return render_template("staff/dashboard.html", active="dashboard")

    @app.get("/system/accounts/new")
    def account_add_page() -> str:
        return _account_add_page({}, {})

    @app.post("/system/accounts/new")
    def account_add() -> Response | str:
        form = {key: request.form.get(key, "") for key in ACCOUNT_FIELDS}
        errors = {
            "full_name": accounts.check_full_name(form["full_name"]),
            "email": accounts.check_email(form["email"]),
            "password": accounts.check_password(form["password"]),
        }
        if any(errors.values()) or form["role"] not in accounts.ROLES:
            return _account_add_page(form, errors)
        with mutation(g.db):
            accounts.create_account(
                g.db,
                wall_ms=_clock().wall_ms,
                full_name=form["full_name"],
                email=form["email"],
                role=form["role"],
                password=form["password"],
                temporary_password=True,
                actor_id=g.account["id"],
            )
        full_name = form["full_name"].strip()
        return _redirect_with_toast("/system#staff-accounts", f"Account added for {full_name}.")

    def _account_add_page(form: dict[str, str], errors: dict[str, list[str]]) -> str:
        return render_template(
            "staff/account_add.html",
            active="system",
            form=form,
            errors=errors,
            username=accounts.generate_username(form.get("full_name", "")),
        )

    @app.get("/system/accounts/<username>")
    def account_edit_page(username: str) -> str:
        return _account_edit_page(_person(username))

    @app.post("/system/accounts/<username>")
    def account_edit(username: str) -> Response | str:
        person = _person(username)
        form = {key: request.form.get(key, "") for key in ACCOUNT_FIELDS}
        errors = {
            "full_name": accounts.check_full_name(form["full_name"]),
            "email": accounts.check_email(form["email"]),
        }
        if any(errors.values()) or form["role"] not in accounts.ROLES:
            return _account_edit_page(person, form=form, errors=errors)
        now = _clock().wall_ms
        actor = g.account["id"]
        try:
            with mutation(g.db):
                accounts.update_details(
                    g.db,
                    wall_ms=now,
                    account_id=person["id"],
                    full_name=form["full_name"],
                    email=form["email"],
                    actor_id=actor,
                )
                accounts.set_role(
                    g.db, wall_ms=now, account_id=person["id"], role=form["role"], actor_id=actor
                )
                if request.form.get("regenerate"):
                    accounts.regenerate_username(
                        g.db, wall_ms=now, account_id=person["id"], actor_id=actor
                    )
        except accounts.AccountError:
            return _account_edit_page(_person(username), form=form, errors=errors)
        full_name = form["full_name"].strip()
        return _redirect_with_toast("/system#staff-accounts", f"Changes saved for {full_name}.")

    @app.post("/system/accounts/<username>/reset-password")
    def account_reset_password(username: str) -> Response | str:
        person = _person(username)
        password = request.form.get("password", "")
        problems = accounts.check_password(password)
        if problems:
            return _account_edit_page(person, reset_errors=problems)
        with mutation(g.db):
            accounts.reset_password(
                g.db,
                wall_ms=_clock().wall_ms,
                account_id=person["id"],
                password=password,
                actor_id=g.account["id"],
            )
        return _redirect_with_toast(
            f"/system/accounts/{username}", f"{person['full_name']}’s password is reset."
        )

    @app.post("/system/accounts/<username>/deactivate")
    def account_deactivate(username: str) -> Response:
        return _set_active(username, False, "{}’s account is deactivated.")

    @app.post("/system/accounts/<username>/restore")
    def account_restore(username: str) -> Response:
        return _set_active(username, True, "Account restored for {}.")

    def _set_active(username: str, active: bool, wording: str) -> Response:
        person = _person(username)
        try:
            with mutation(g.db):
                accounts.set_active(
                    g.db,
                    wall_ms=_clock().wall_ms,
                    account_id=person["id"],
                    active=active,
                    actor_id=g.account["id"],
                )
        except accounts.AccountError:
            return redirect(f"/system/accounts/{username}")
        return _redirect_with_toast(
            f"/system/accounts/{username}", wording.format(person["full_name"])
        )

    def _person(username: str) -> sqlite3.Row:
        row = accounts.by_username(g.db, username)
        if row is None:
            abort(404)
        return row

    def _account_edit_page(
        person: sqlite3.Row,
        form: dict[str, str] | None = None,
        errors: dict[str, list[str]] | None = None,
        reset_errors: list[str] | None = None,
    ) -> str:
        shown = form or {
            "full_name": person["full_name"],
            "email": person["email"],
            "role": person["role"],
        }
        return render_template(
            "staff/account_edit.html",
            active="system",
            person=person,
            form=shown,
            errors=errors or {},
            reset_errors=reset_errors or [],
            summary=_account_summary(person, g.db),
            only_administrator=accounts.only_active_administrator(g.db, person["id"]),
            regenerated=accounts.generate_username(shown["full_name"]),
            regenerate=bool(request.form.get("regenerate")),
        )

    @app.get("/tokens")
    def tokens_page() -> str:
        tokens = Tokens(g.db)
        rows = tokens.rows(_clock())
        form = request.args.get("check-out") or request.args.get("check-in")
        languages = _published_languages(g.db)
        language_options = [{"value": row["id"], "label": row["name"]} for row in languages]
        return render_template(
            "staff/tokens.html",
            active="tokens",
            rows=rows,
            counts=tokens.counts(rows),
            language_groups=[("", language_options)],
            languages=languages,
            battery_reported=any(row["battery"] is not None for row in rows),
            can_retire=g.account["role"] == "administrator",
            closed=not installation(g.db)["is_open"],
            state=tokens.checks(form) if form else None,
            main_language=tokens.main_language(),
            kept_language=next(
                (row["id"] for row in languages if row["id"] == request.args.get("language")),
                None,
            ),
            open_lost=request.args.get("mark-lost", ""),
        )

    @app.get("/tokens/register")
    def token_register_page() -> str:
        tokens = Tokens(g.db)
        now = _clock()
        return render_template(
            "staff/token_register.html",
            active="tokens",
            beacons=tokens.heard_beacons(now),
            recent=tokens.registered_today(now),
            next_number=tokens.next_number(now),
        )

    @app.get("/api/tokens/check")
    def token_check() -> Response:
        result = Tokens(g.db).checks(request.args.get("number", ""))
        return jsonify(result)

    @app.get("/api/tokens/tag")
    def token_tag() -> Response:
        read = pairing.tag_read(g.db, request.args.get("attempt", ""))
        return jsonify(read or {"tag": None, "object": None})

    @app.post("/tokens/register/attempt")
    def token_register_attempt() -> Response:
        return jsonify({"attempt": pairing.begin(g.db, request.form.get("beacon"), _clock())})

    @app.post("/tokens/check-out")
    def token_check_out() -> Response:
        number = request.form.get("check-out-number", "").strip()
        language = request.form.get("language", "")
        name = next(
            (
                row["name"]
                for row in _published_languages(g.db)
                if row["id"] == language
            ),
            None,
        )
        if name is None:
            return redirect(f"/tokens?check-out={quote(number)}")
        try:
            with mutation(g.db):
                Tokens(g.db).check_out(number, language, str(uuid4()), _clock())
        except TokenError:
            return redirect(f"/tokens?check-out={quote(number)}")
        return _redirect_with_toast("/tokens", f"Token {number} checked out in {name}.")

    @app.post("/tokens/check-in")
    def token_check_in() -> Response:
        number = request.form.get("check-in-number", "").strip()
        tokens = Tokens(g.db)
        if tokens.at_desk(number):
            return redirect(f"/tokens?check-in={quote(number)}")
        try:
            with mutation(g.db):
                tokens.check_in(number, str(uuid4()), _clock())
        except TokenError:
            return redirect(f"/tokens?check-in={quote(number)}")
        kept = request.form.get("keep", "").strip()
        location = (
            f"/tokens?keep={quote(kept)}&language={quote(request.form.get('language', ''))}"
            if kept
            else "/tokens"
        )
        return _redirect_with_toast(
            location, f"Token {number} checked in and is ready for the next visitor."
        )

    @app.post("/tokens/mark-lost")
    def token_mark_lost() -> Response:
        number = request.form.get("number", "").strip()
        try:
            with mutation(g.db):
                Tokens(g.db).mark_lost(number, str(uuid4()), _clock())
        except TokenError as refusal:
            return _redirect_with_toast("/tokens", refusal.message, "error")
        return _redirect_with_toast("/tokens", f"Token {number} marked lost.")

    @app.post("/tokens/retire")
    def token_retire() -> Response:
        if g.account["role"] != "administrator":
            return Response(ADMINISTRATORS_ONLY, status=403)
        number = request.form.get("number", "").strip()
        try:
            with mutation(g.db):
                Tokens(g.db).retire(number, str(uuid4()), _clock())
        except TokenError as refusal:
            return _redirect_with_toast("/tokens", refusal.message, "error")
        return _redirect_with_toast("/tokens", f"Token {number} retired.")

    @app.post("/tokens/register")
    def token_register() -> Response | tuple[Response, int]:
        number = request.form.get("number", "").strip()
        beacon = request.form.get("beacon", "").strip()
        tag = pairing.tag_for(g.db, request.form.get("attempt", ""))
        if tag is None:
            return (
                jsonify(
                    {
                        "ok": False,
                        "field": "tag",
                        "error": (
                            "Place the token in the Mystery Object so its reader reads the tag."
                        ),
                    }
                ),
                400,
            )
        try:
            with mutation(g.db):
                Tokens(g.db).register(number, beacon, tag, _clock())
        except TokenError as refusal:
            return jsonify({"ok": False, "field": refusal.code, "error": refusal.message}), 400
        response = jsonify({"ok": True})
        _set_toast(response, f"Token {number} registered.")
        return response

    def _published_languages(db: sqlite3.Connection) -> list[dict[str, str]]:
        return [
            {"id": row["id"], "name": row["name"]}
            for row in db.execute(
                "SELECT id, name FROM language WHERE story_id=? AND published=1 ORDER BY name",
                (installation(db)["story_id"],),
            )
        ]

    @app.get("/system")
    def system_page() -> str:
        row = g.account
        listed = _staff_accounts(g.db, row["id"]) if row["role"] == "administrator" else None
        return render_template("staff/system.html", active="system", staff_accounts=listed)

    @app.get("/issues")
    def issues_page() -> str:
        return render_template("staff/issues.html", active="issues")

    @app.get("/api/status")
    def status() -> Response:
        return jsonify(
            {
                "badge": g.state["badge"],
                "issues_summary": g.state["issues_summary"],
                "issues_html": render_template("staff/issue_list.html"),
            }
        )

    @app.get("/login")
    def login_page() -> Response:
        if g.account is not None:
            return redirect("/")
        notice = (
            {"title": LOGGED_OUT_TITLE, "body": LOGGED_OUT_BODY}
            if request.args.get("reason") == "expired"
            else None
        )
        returning = request.cookies.get(RETURNING_COOKIE, "")
        return _login_response(notice=notice, username=returning, prefill=True)

    @app.post("/login")
    def login_submit() -> Response:
        db = g.db
        now = _clock().wall_ms
        username = (request.form.get("username") or "").strip().lower()
        password = request.form.get("password") or ""
        keep = request.form.get("keep") == "on"
        address = _client_address()
        if sessions.throttled(username, address, now):
            return _login_response(error=LOGIN_MISMATCH, username=username, keep=keep)
        account = accounts.by_username(db, username)
        matched = accounts.password_matches_account(password, account)
        if account is None or not matched:
            sessions.record_failure(username, address, now)
            if account is not None:
                log_activity(db, now, "login_failed", {"account": account["id"]})
                db.commit()
            return _login_response(error=LOGIN_MISMATCH, username=username, keep=keep)
        if not account["active"]:
            log_activity(db, now, "login_failed", {"account": account["id"]})
            db.commit()
            return _login_response(error=LOGIN_DEACTIVATED, username=username, keep=keep)
        with mutation(db):
            sessions.clear_failures(username)
            cookie = sessions.new_session(
                db,
                wall_ms=now,
                account_id=account["id"],
                revision=account["revision"],
                persistent=keep,
            )
            db.execute("UPDATE staff_account SET last_login_ms=? WHERE id=?", (now, account["id"]))
            log_activity(db, now, "login", {"account": account["id"]}, actor_id=account["id"])
        response = redirect("/choose-password" if account["temporary_password"] else "/")
        _session_cookie(response, cookie, persistent=keep)
        _clear_cookie(response, RETURNING_COOKIE)
        _clear_cookie(response, CSRF_COOKIE)
        return response

    @app.post("/logout")
    def logout() -> Response:
        db = g.db
        sessions.sign_out(db, _session_value())
        db.commit()
        response = redirect("/login")
        _clear_cookie(response, SESSION_COOKIE)
        return response

    @app.get("/account")
    def your_account_page() -> str:
        row = g.account
        shown = {"full_name": row["full_name"], "email": row["email"], "theme": row["theme"]}
        return _your_account_page(shown, {})

    @app.post("/account")
    def your_account_save() -> Response | str:
        row = g.account
        form = {key: request.form.get(key, "") for key in ("full_name", "email")}
        form["theme"] = "high_contrast" if request.form.get("high_contrast") else "default"
        errors = {
            "full_name": accounts.check_full_name(form["full_name"]),
            "email": accounts.check_email(form["email"]),
            **_password_change_errors(row),
        }
        if any(errors.values()):
            return _your_account_page(form, errors)
        now = _clock().wall_ms
        new_password = request.form.get("new_password", "")
        with mutation(g.db):
            accounts.update_details(
                g.db,
                wall_ms=now,
                account_id=row["id"],
                full_name=form["full_name"],
                email=form["email"],
                actor_id=row["id"],
            )
            accounts.set_theme(g.db, account_id=row["id"], theme=form["theme"])
            if new_password:
                accounts.change_password(
                    g.db,
                    wall_ms=now,
                    account_id=row["id"],
                    password=new_password,
                    kind="password_changed",
                    actor_id=row["id"],
                )
                cookie = sessions.new_session(
                    g.db,
                    wall_ms=now,
                    account_id=row["id"],
                    revision=row["revision"] + 1,
                    persistent=bool(row["persistent"]),
                )
        response = _redirect_with_toast("/account", YOUR_CHANGES_SAVED)
        if new_password:
            _session_cookie(response, cookie, persistent=bool(row["persistent"]))
        return response

    def _password_change_errors(row: sqlite3.Row) -> dict[str, list[str]]:
        current = request.form.get("current_password", "")
        new_password = request.form.get("new_password", "")
        confirm = request.form.get("confirm_password", "")
        if not (current or new_password or confirm):
            return {}
        now = _clock().wall_ms
        address = _client_address()
        person = accounts.by_username(g.db, row["username"])
        matched = not sessions.throttled(row["username"], address, now) and (
            accounts.password_matches_account(current, person)
        )
        if matched:
            sessions.clear_failures(row["username"])
        else:
            sessions.record_failure(row["username"], address, now)
        return {
            "current_password": [] if matched else [NOT_CURRENT_PASSWORD],
            "new_password": accounts.check_password(new_password),
            "confirm_password": [] if new_password == confirm else [SAME_PASSWORD_TWICE],
        }

    def _your_account_page(form: dict[str, str], errors: dict[str, list[str]]) -> str:
        return render_template(
            "staff/your_account.html",
            active=None,
            form=form,
            errors=errors,
            role=ROLE_LABEL[g.account["role"]],
        )

    @app.post("/account/theme")
    def toggle_theme() -> Response:
        row = g.account
        other = "default" if row["theme"] == "high_contrast" else "high_contrast"
        with mutation(g.db):
            accounts.set_theme(g.db, account_id=row["id"], theme=other)
        return redirect(_local_path(request.form.get("next", "")))

    @app.get("/choose-password")
    def choose_page() -> Response:
        if not g.account["temporary_password"]:
            return redirect("/")
        return _choose_response()

    @app.post("/choose-password")
    def choose_submit() -> Response:
        row = g.account
        if not row["temporary_password"]:
            return redirect("/")
        db = g.db
        now = _clock().wall_ms
        password = request.form.get("password") or ""
        confirm = request.form.get("confirm") or ""
        password_errors = accounts.check_password(password)
        confirm_errors = [] if password == confirm else [SAME_PASSWORD_TWICE]
        if password_errors or confirm_errors:
            return _choose_response(password_errors, confirm_errors)
        with mutation(db):
            accounts.change_password(
                db,
                wall_ms=now,
                account_id=row["id"],
                password=password,
                kind="password_changed",
                actor_id=row["id"],
            )
            cookie = sessions.new_session(
                db,
                wall_ms=now,
                account_id=row["id"],
                revision=row["revision"] + 1,
                persistent=bool(row["persistent"]),
            )
        response = redirect("/")
        _session_cookie(response, cookie, persistent=bool(row["persistent"]))
        return response

    @app.get("/setup")
    def setup_page() -> Response:
        return _setup_response()

    @app.post("/setup")
    def setup_submit() -> Response:
        db = g.db
        now = _clock().wall_ms
        full_name = request.form.get("full_name") or ""
        email = request.form.get("email") or ""
        password = request.form.get("password") or ""
        errors = {
            "full_name": accounts.check_full_name(full_name),
            "email": accounts.check_email(email),
            "password": accounts.check_password(password),
        }
        if any(errors.values()):
            return _setup_response(errors=errors, full_name=full_name, email=email)
        cookie: str | None = None
        with mutation(db):
            if accounts.account_count(db):
                return redirect("/")
            account_id = accounts.create_account(
                db,
                wall_ms=now,
                full_name=full_name,
                email=email,
                role="administrator",
                password=password,
            )
            cookie = sessions.new_session(
                db,
                wall_ms=now,
                account_id=account_id,
                revision=0,
                persistent=False,
            )
        first_name = full_name.split()[0]
        response = _redirect_with_toast("/", f"Welcome, {first_name}. Your account is ready.")
        _session_cookie(response, cookie)
        _clear_cookie(response, CSRF_COOKIE)
        return response

    @app.post("/setup/restore")
    def restore_inspect() -> Response:
        upload = request.files.get("backup")
        try:
            if upload is None:
                raise RestoreRefused("incomplete")
            facts = inspect_backup(upload.stream)
        except RestoreRefused as refused:
            return _setup_response(
                restore_error=refused_message(refused.reason, refused.backup_version)
            )
        return _setup_response(facts=facts)

    @app.post("/setup/restore/confirm")
    def restore_confirm() -> Response:
        return _setup_response(restore_error=RESTORE_FAILED_MESSAGE)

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

    def _login_response(
        error: str = "",
        username: str = "",
        keep: bool = False,
        notice: dict[str, str] | None = None,
        prefill: bool = False,
    ) -> Response:
        token, fresh = _csrf_token()
        response = Response(
            render_template(
                "staff/login.html",
                error=error,
                notice=notice,
                username=username,
                keep=keep,
                csrf_token=token,
                admins=_joined_names(accounts.active_administrator_names(g.db)),
            ),
            mimetype="text/html",
        )
        if fresh:
            _set_cookie(response, CSRF_COOKIE, token)
        if prefill:
            _clear_cookie(response, RETURNING_COOKIE)
        return response

    def _choose_response(
        password_errors: list[str] | None = None,
        confirm_errors: list[str] | None = None,
    ) -> Response:
        return Response(
            render_template(
                "staff/choose_password.html",
                password_errors=password_errors or [],
                confirm_errors=confirm_errors or [],
                csrf_token=g.account["csrf"],
            ),
            mimetype="text/html",
        )

    def _setup_response(
        errors: dict[str, list[str]] | None = None,
        full_name: str = "",
        email: str = "",
        facts: dict[str, object] | None = None,
        restore_error: str = "",
    ) -> Response:
        token, fresh = _csrf_token()
        response = Response(
            render_template(
                "staff/setup.html",
                errors=errors or {},
                full_name=full_name,
                email=email,
                username=accounts.generate_username(full_name),
                facts=facts,
                restore_error=restore_error,
                csrf_token=token,
            ),
            mimetype="text/html",
        )
        if fresh:
            _set_cookie(response, CSRF_COOKIE, token)
        return response

    return app
