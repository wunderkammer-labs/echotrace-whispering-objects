import sqlite3

from flask import Blueprint, g, redirect, render_template, request
from werkzeug import Response

from hub.dashboard.common import (
    CSRF_COOKIE,
    RETURNING_COOKIE,
    ROLE_LABEL,
    SESSION_COOKIE,
    _clear_cookie,
    _csrf_token,
    _joined_names,
    _session_cookie,
    _session_value,
    _set_cookie,
    _state_root,
    client_address,
    redirect_with_toast,
    staff_clock,
    write_recovery_stick,
)
from hub.db.store import mutation
from hub.services import (
    accounts,
    recovery_media,
    sessions,
    system_clock,
)
from hub.services.activity import log_activity

auth_bp = Blueprint("staff_auth", __name__)
LOGIN_MISMATCH = "That username and password don’t match. Check them and try again."
NOT_CURRENT_PASSWORD = "That isn’t your current password."
SAME_PASSWORD_TWICE = "Type the same password twice."
YOUR_CHANGES_SAVED = "Your changes are saved."
LOGIN_DEACTIVATED = "This account is deactivated. Ask an administrator to restore it."
LOGGED_OUT_TITLE = "You were logged out"
LOGGED_OUT_BODY = (
    "Nothing happened for 30 minutes, so the dashboard logged you out. Log in to carry on."
)


def _local_path(target: str) -> str:
    if target.startswith("/") and not target.startswith(("//", "/\\")):
        return target
    return "/"


@auth_bp.get("/login")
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


@auth_bp.post("/login")
def login_submit() -> Response:
    db = g.db
    now = staff_clock().wall_ms
    username = (request.form.get("username") or "").strip().lower()
    password = request.form.get("password") or ""
    keep = request.form.get("keep") == "on"
    address = client_address()
    if sessions.throttled(username, address, now):
        return _login_response(error=LOGIN_MISMATCH, username=username, keep=keep)
    account = accounts.by_username(db, username)
    matched = accounts.password_matches_account(password, account)
    if account is None or not matched:
        sessions.record_failure(username, address, now)
        if account is not None:
            log_activity(
                db, now, "login_failed", {"account": account["id"]},
                actor_id=account["id"],
            )
            db.commit()
        else:
            log_activity(db, now, "login_failed_unknown", {})
            db.commit()
        return _login_response(error=LOGIN_MISMATCH, username=username, keep=keep)
    if not account["active"]:
        log_activity(
            db, now, "login_failed", {"account": account["id"]},
            actor_id=account["id"],
        )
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
    sessions.remember_login(username, address, now)
    response = redirect("/choose-password" if account["temporary_password"] else "/")
    _session_cookie(response, cookie, persistent=keep)
    _clear_cookie(response, RETURNING_COOKIE)
    _clear_cookie(response, CSRF_COOKIE)
    return response


@auth_bp.post("/logout")
def logout() -> Response:
    db = g.db
    sessions.sign_out(db, _session_value())
    db.commit()
    response = redirect("/login")
    _clear_cookie(response, SESSION_COOKIE)
    return response


@auth_bp.get("/account")
def your_account_page() -> str:
    row = g.account
    shown = {"full_name": row["full_name"], "email": row["email"], "theme": row["theme"]}
    return _your_account_page(shown, {})


@auth_bp.post("/account")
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
    now = staff_clock().wall_ms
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
    response = redirect_with_toast("/account", YOUR_CHANGES_SAVED)
    if new_password:
        _session_cookie(response, cookie, persistent=bool(row["persistent"]))
    return response


def _password_change_errors(row: sqlite3.Row) -> dict[str, list[str]]:
    current = request.form.get("current_password", "")
    new_password = request.form.get("new_password", "")
    confirm = request.form.get("confirm_password", "")
    if not (current or new_password or confirm):
        return {}
    now = staff_clock().wall_ms
    address = client_address()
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


@auth_bp.post("/account/theme")
def toggle_theme() -> Response:
    row = g.account
    other = "default" if row["theme"] == "high_contrast" else "high_contrast"
    with mutation(g.db):
        accounts.set_theme(g.db, account_id=row["id"], theme=other)
    return redirect(_local_path(request.form.get("next", "")))


@auth_bp.get("/choose-password")
def choose_page() -> Response:
    if not g.account["temporary_password"]:
        return redirect("/")
    return _choose_response()


@auth_bp.post("/choose-password")
def choose_submit() -> Response:
    row = g.account
    if not row["temporary_password"]:
        return redirect("/")
    db = g.db
    now = staff_clock().wall_ms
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


@auth_bp.get("/setup")
def setup_page() -> Response:
    return _setup_response()


@auth_bp.post("/setup/certificate")
def setup_certificate() -> Response:
    return _setup_response(certificate_error=recovery_media.request("certificate"))


@auth_bp.get("/setup-recovery")
def setup_recovery() -> str:
    return render_template("staff/setup_recovery.html", recovery_error="")


@auth_bp.post("/setup-recovery")
def setup_recovery_submit() -> Response | tuple[str, int]:
    if request.form.get("action") == "later":
        recovery_media.sync_issues(g.db, _state_root(), staff_clock())
        return redirect("/")
    error = write_recovery_stick()
    if error:
        return render_template("staff/setup_recovery.html", recovery_error=error), 400
    return redirect_with_toast("/", "Recovery stick saved.")


@auth_bp.post("/setup")
def setup_submit() -> Response:
    db = g.db
    now = staff_clock().wall_ms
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
        system_clock.adopt_system_zone(db)
        cookie = sessions.new_session(
            db,
            wall_ms=now,
            account_id=account_id,
            revision=0,
            persistent=False,
        )
    first_name = full_name.split()[0]
    destination = "/setup-recovery" if recovery_media.configured_socket() else "/"
    response = redirect_with_toast(
        destination, f"Welcome, {first_name}. Your account is ready.",
    )
    _session_cookie(response, cookie)
    _clear_cookie(response, CSRF_COOKIE)
    return response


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
    certificate_error: str = "",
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
            certificate_configured=recovery_media.configured_socket() is not None
            and not (_state_root() / "transport" / "replacement-hub").is_file(),
            certificate_ready=(_state_root() / "transport" / "certificate-stick").is_file(),
            certificate_error=certificate_error,
        ),
        mimetype="text/html",
    )
    if fresh:
        _set_cookie(response, CSRF_COOKIE, token)
    return response
