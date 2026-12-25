import io
import shutil
import sqlite3
import zipfile
from collections.abc import Iterator, Mapping
from contextlib import closing, contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from flask import Blueprint, abort, g, jsonify, redirect, render_template, request, send_file
from itsdangerous import BadData, URLSafeTimedSerializer
from werkzeug import Response

from hub import __version__, export_job
from hub.dashboard.auth import (
    _setup_response,
)
from hub.dashboard.common import (
    CSRF_COOKIE,
    ROLE_LABEL,
    THEME_BY_ACCOUNT,
    _assets_root,
    _generation_root,
    _import_hosts,
    _session_value,
    _set_toast,
    _state_root,
    _story_name,
    _time_zones,
    redirect_with_toast,
    staff_clock,
    write_recovery_stick,
)
from hub.dashboard.web_records import note
from hub.dashboard.web_records import save as save_records
from hub.db.store import connect, mutation
from hub.services import (
    accounts,
    activity_view,
    backup,
    backup_downloads,
    clock_state,
    device_logs,
    diagnostics,
    museum_logo,
    object_join,
    pictures,
    recovery_media,
    releases,
    restore_queue,
    support_bundle,
    system_clock,
    system_settings,
    update_check,
)
from hub.services import (
    cards as cards_service,
)
from hub.services.activity import log_activity
from hub.services.generation import Generations
from hub.services.issue_rows import clock
from hub.services.releases import configured_repository
from hub.services.restore import (
    RESTORE_FAILED_MESSAGE,
    RestoreRefused,
    refused_message,
)
from hub.services.time import local_moment
from hub.services.visits import installation, previous_operation, remember_operation

system_bp = Blueprint("staff_system", __name__)
ACCOUNT_FIELDS = ("full_name", "email", "role", "password")
UPLOAD_FAILED_MESSAGE = "The upload didn’t finish. Nothing was changed. Upload the file again."


def _login_day(wall_ms: int, now_ms: int, timezone: str) -> tuple[str, str]:
    day = local_moment(wall_ms, timezone).date()
    today = local_moment(now_ms, timezone).date()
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
        person["last_login_ms"], staff_clock().wall_ms, installation(db)["timezone"]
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
    now = staff_clock().wall_ms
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


def _backup_display(db: sqlite3.Connection, local: datetime) -> tuple[str, str]:
    last = db.execute(
        "SELECT max(made) FROM ("
        " SELECT occurred_ms AS made FROM activity_log WHERE kind='backup_downloaded'"
        " UNION ALL SELECT json_extract(details,'$.backup_made_ms') FROM activity_log"
        " WHERE kind='backup_restored')"
    ).fetchone()[0]
    if last is None:
        return (
            "No backup yet",
            "Download one and keep it away from the hub, on the museum’s own computer"
            " or shared drive.",
        )
    made = datetime.fromtimestamp(last / 1000, local.tzinfo)
    days = max(0, (local.date() - made.date()).days)
    if days == 0:
        value = "Last backup: today"
    elif days == 1:
        value = "Last backup: 1 day ago"
    else:
        value = f"Last backup: {days} days ago"
    return value, "Save a copy of the exhibit and its settings."


@system_bp.get("/system/accounts/new")
def account_add_page() -> str:
    return _account_add_page({}, {}, str(uuid4()))


@system_bp.post("/system/accounts/new")
def account_add() -> Response | str:
    operation = request.form.get("operation", "").strip() or str(uuid4())
    form = {key: request.form.get(key, "") for key in ACCOUNT_FIELDS}
    errors = {
        "full_name": accounts.check_full_name(form["full_name"]),
        "email": accounts.check_email(form["email"]),
        "password": accounts.check_password(form["password"]),
    }
    if any(errors.values()) or form["role"] not in accounts.ROLES:
        return _account_add_page(form, errors, operation)
    now = staff_clock()
    with mutation(g.db):
        remembered = previous_operation(g.db, operation, "account_create", form)
        if remembered is None:
            account_id = accounts.create_account(
                g.db,
                wall_ms=now.wall_ms,
                full_name=form["full_name"],
                email=form["email"],
                role=form["role"],
                password=form["password"],
                temporary_password=True,
                actor_id=g.account["id"],
            )
            remember_operation(g.db, operation, "account_create", form, account_id, now)
    full_name = form["full_name"].strip()
    return redirect_with_toast("/system#staff-accounts", f"Account added for {full_name}.")


def _account_add_page(
    form: dict[str, str], errors: dict[str, list[str]], operation: str
) -> str:
    return render_template(
        "staff/account_add.html",
        active="system",
        form=form,
        errors=errors,
        operation=operation,
        username=accounts.generate_username(form.get("full_name", "")),
    )


@system_bp.get("/system/accounts/<username>")
def account_edit_page(username: str) -> str:
    return _account_edit_page(_person(username))


@system_bp.post("/system/accounts/<username>")
def account_edit(username: str) -> Response | str:
    person = _person(username)
    form = {key: request.form.get(key, "") for key in ACCOUNT_FIELDS}
    errors = {
        "full_name": accounts.check_full_name(form["full_name"]),
        "email": accounts.check_email(form["email"]),
    }
    if any(errors.values()) or form["role"] not in accounts.ROLES:
        return _account_edit_page(person, form=form, errors=errors)
    now = staff_clock().wall_ms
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
    except accounts.AccountError as error:
        note(error)
        return _account_edit_page(_person(username), form=form, errors=errors)
    full_name = form["full_name"].strip()
    return redirect_with_toast("/system#staff-accounts", f"Changes saved for {full_name}.")


@system_bp.post("/system/accounts/<username>/reset-password")
def account_reset_password(username: str) -> Response | str:
    person = _person(username)
    password = request.form.get("password", "")
    problems = accounts.check_password(password)
    if problems:
        return _account_edit_page(person, reset_errors=problems)
    with mutation(g.db):
        accounts.reset_password(
            g.db,
            wall_ms=staff_clock().wall_ms,
            account_id=person["id"],
            password=password,
            actor_id=g.account["id"],
        )
    return redirect_with_toast(
        f"/system/accounts/{username}", f"{person['full_name']}’s password is reset."
    )


@system_bp.post("/system/accounts/<username>/deactivate")
def account_deactivate(username: str) -> Response:
    return _set_active(username, False, "{}’s account is deactivated.")


@system_bp.post("/system/accounts/<username>/restore")
def account_restore(username: str) -> Response:
    return _set_active(username, True, "Account restored for {}.")


def _set_active(username: str, active: bool, wording: str) -> Response:
    person = _person(username)
    try:
        with mutation(g.db):
            accounts.set_active(
                g.db,
                wall_ms=staff_clock().wall_ms,
                account_id=person["id"],
                active=active,
                actor_id=g.account["id"],
            )
    except accounts.AccountError as error:
        note(error)
        return redirect(f"/system/accounts/{username}")
    return redirect_with_toast(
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


def render_system(
    editing: str = "", setting_error: str = "", restore_facts: dict[str, object] | None = None,
    update_facts: dict[str, str] | None = None, refused: Mapping[str, str] | None = None,
    error_field: str = "",
) -> str:
    row = g.account
    listed = _staff_accounts(g.db, row["id"]) if row["role"] == "administrator" else None
    hub = installation(g.db)
    defaults = system_settings.object_defaults(g.db)
    disk = shutil.disk_usage(_generation_root())
    local = local_moment(staff_clock().wall_ms, hub["timezone"])
    date = f"{local:%B} {local.day}, {local.year}"
    clock = f"{local.hour % 12 or 12}:{local:%M %p}".lower()
    distances = (
        f"Notice {defaults.notice_mm / 1000:g} m · Lean in {defaults.lean_mm / 1000:g} m"
        f" · Listen {defaults.listen_mm / 10:g} cm"
    )
    used_gb, free_gb = round(disk.used / 10**9), round(disk.free / 10**9)
    backup_date, backup_helper = _backup_display(g.db, local)
    log_first, log_last = device_logs.date_range(g.db, staff_clock().wall_ms)
    oldest = g.db.execute("SELECT min(occurred_ms) FROM device_log").fetchone()[0]
    log_size = g.db.execute(
        "SELECT coalesce(sum(24+length(cast(kind AS blob))+length(cast(details AS blob))"
        "+coalesce(length(cast(node_id AS blob)),0)),0) FROM device_log"
    ).fetchone()[0]
    if oldest is None:
        log_kept = "The last 90 days. No entries yet."
    else:
        oldest_local = local_moment(oldest, hub["timezone"])
        log_oldest = f"{oldest_local:%B} {oldest_local.day}, {oldest_local.year}"
        log_size_text = (
            f"{log_size / 1_000_000:.1f} MB" if log_size >= 1_000_000
            else f"{log_size / 1000:.1f} KB"
        )
        log_kept = f"The last 90 days. Oldest entry {log_oldest}. {log_size_text}."
    update = update_check.current(_state_root())
    update_checked = ""
    if update.checked_ms:
        checked = local_moment(update.checked_ms, hub["timezone"])
        update_checked = f"{checked:%B} {checked.day}, {checked.year}"
        if checked.date() == local.date():
            update_checked = (
                f"today at {checked.hour % 12 or 12}:{checked:%M} {checked:%p}".lower()
            )
    pending_id = restore_queue.active(_state_root())
    pending_operation = (
        restore_queue.operation(_state_root(), pending_id) if pending_id else {}
    )
    update_running = str(pending_operation.get("version") or "") if pending_id else ""
    restore_running = bool(pending_id and not update_running)
    zones = _time_zones() if listed is not None else ()
    return render_template(
        "staff/system.html", active="system", staff_accounts=listed, hub=hub,
        date_time=f"{date}, {clock}",
        time_zone_label=system_settings.time_zone_label(hub["timezone"]),
        time_zone_groups=system_settings.time_zone_options(zones, hub["timezone"]),
        hub_address=cards_service.HUB_ADDRESS, distances=distances,
        storage=f"{used_gb} GB used of {used_gb + free_gb} GB", storage_free=f"{free_gb} GB free.",
        defaults=defaults, own_values=system_settings.objects_with_own_values(g.db),
        editing=editing, setting_error=setting_error,
        form={
            "wifi_name": hub["wifi_name"] or "", "timezone": hub["timezone"],
            "date": date, "time": clock, **system_settings.form_values(defaults),
            **(refused or {}),
        },
        field_errors={error_field: [setting_error]} if error_field else {},
        backup_date=backup_date, backup_helper=backup_helper, restore_facts=restore_facts,
        update=update, software_version=__version__, update_checked=update_checked,
        update_facts=update_facts, update_running=update_running,
        restore_running=restore_running,
        update_failed=restore_queue.last_update_failed(_state_root()),
        release_repository=configured_repository(),
        waiting_objects=object_join.waiting(g.db) if listed is not None else [],
        recovery_stick=recovery_media.status(g.db, _state_root())
        if listed is not None else "",
        clock_online=clock_state.os_clock_synchronised() if listed is not None else False,
        time_zones=zones,
        log_first=log_first.isoformat(), log_last=log_last.isoformat(),
        log_default=max(log_first, log_last - timedelta(days=6)).isoformat(),
        log_kept=log_kept,
        activity_first=(log_last - timedelta(days=activity_view.KEPT_DAYS - 1)).isoformat(),
        activity_presets=activity_view.PRESETS,
    )


@system_bp.get("/system")
def system_page() -> str:
    return render_system()


@system_bp.post("/system/recovery-stick")
def update_recovery_stick() -> Response | tuple[str, int]:
    error = write_recovery_stick()
    if error:
        return render_system("recovery-stick", error), 400
    return redirect_with_toast("/system#hub-settings", "Recovery stick saved.")


@system_bp.post("/system/waiting-objects/<identifier>/<action>")
def decide_object_join(identifier: str, action: str) -> Response | tuple[str, int]:
    if action not in {"approve", "deny"}:
        abort(404)
    if action == "approve" and not installation(g.db)["clock_confirmed"]:
        return render_system(
            "waiting-objects",
            "Confirm the hub’s date and time in Hub settings before approving an object.",
        ), 400
    if not object_join.decide(
        g.db, identifier, action == "approve", g.account["id"], staff_clock().wall_ms,
    ):
        return render_system("waiting-objects", "This object is no longer waiting."), 409
    recovery_media.sync_issues(g.db, _state_root(), staff_clock())
    return redirect("/system#hub-settings")


@system_bp.post("/system/settings/<field>")
def save_system_setting(field: str) -> Response | tuple[str, int]:
    if field not in (
        "wifi_name", "paper", "confirm-clock", "date-time", *system_settings.DEFAULT_FIELDS,
    ):
        abort(404)
    section = "museum-settings" if field in ("wifi_name", "paper") else "hub-settings"
    destination = f"/system#{section}"
    try:
        if field == "confirm-clock":
            system_settings.confirm_clock(g.db, g.account["id"], staff_clock())
            return redirect_with_toast(destination, "Date and time confirmed.")
        if field == "date-time":
            system_clock.request(request.form, g.account["id"])
            return redirect_with_toast(destination, "Date and time saved.")
        changed = system_settings.change(
            g.db, field, request.form, g.account["id"], staff_clock(),
        )
    except ValueError as error:
        note(error)
        if field == "confirm-clock":
            return redirect_with_toast(destination, str(error), "error")
        return render_system(
            field, str(error), refused=request.form, error_field=getattr(error, "field", ""),
        ), 400
    if changed and field == "wifi_name":
        message = "Wi-Fi network name updated. Print new cards in Visitor Cards."
        return redirect_with_toast(destination, message)
    return redirect(destination)


@system_bp.post("/system/backup")
def download_backup() -> Response:
    now = staff_clock()
    period = device_logs.date_range(g.db, now.wall_ms)[1]
    try:
        with export_job.export_slot(_state_root()), TemporaryDirectory(dir=_state_root()) as work:
            output = Path(work) / "backup.zip"
            with Generations(_state_root()).maintenance(shared=True):
                backup.create(_generation_root(), output, now.wall_ms)
            with mutation(g.db):
                log_activity(g.db, now.wall_ms, "backup_downloaded", actor_id=g.account["id"])
                diagnostics.signal_issue(
                    g.db, "backup_due", "hub", "backup_due", "reminder", False, now,
                )
            response = send_file(
                output.open("rb"), mimetype="application/zip", as_attachment=True,
                download_name=f"echotrace-backup-{period}.zip",
            )
    except export_job.ExportBusy as error:
        note(error)
        return redirect_with_toast("/system#hub-settings", "Another export is preparing.",
                                   "error")
    except (OSError, ValueError, sqlite3.Error, export_job.ExportFailed) as error:
        note(error)
        return redirect_with_toast("/system#hub-settings", "The backup couldn’t be prepared.",
                                   "error")
    response.cache_control.no_store = True
    return response


@system_bp.post("/system/backup/prepare")
def prepare_backup() -> tuple[Response, int]:
    now = staff_clock()
    period = device_logs.date_range(g.db, now.wall_ms)[1]
    try:
        identifier = backup_downloads.start(
            _generation_root(), g.account["digest"], f"echotrace-backup-{period}.zip",
            now.wall_ms,
        )
    except (OSError, export_job.ExportBusy) as error:
        note(error)
        return jsonify({"error": "The backup didn’t download. Try again."}), 409
    return jsonify({"id": identifier}), 202


@system_bp.get("/api/system/backup/<identifier>")
@system_bp.get("/api/system/backup/<identifier>/file")
def backup_download(identifier: str) -> Response:
    found = backup_downloads.status(_generation_root(), g.account["digest"], identifier)
    if found is None:
        abort(404)
    status, path = found
    if not request.path.endswith("/file"):
        response = jsonify(status)
    else:
        if status["state"] != "ready" or not path.is_file():
            abort(409)
        now = staff_clock()
        if _record_download("backup_downloaded", identifier):
            with mutation(g.db):
                diagnostics.signal_issue(
                    g.db, "backup_due", "hub", "backup_due", "reminder", False, now,
                )
        response = send_file(path, as_attachment=True, download_name=status["filename"])
    response.cache_control.no_store = True
    return response


@system_bp.post("/system/support-bundle/prepare")
def prepare_support_bundle() -> tuple[Response, int]:
    now = staff_clock()
    period = device_logs.date_range(g.db, now.wall_ms)[1]
    save_records(_state_root())
    try:
        identifier = backup_downloads.start(
            _generation_root(), g.account["digest"], f"echotrace-support-bundle-{period}.zip",
            now.wall_ms, "support_bundle", support_bundle.settled,
        )
    except (OSError, export_job.ExportBusy) as error:
        note(error)
        return jsonify({"error": "The support bundle couldn’t be prepared."}), 409
    return jsonify({"id": identifier}), 202


@system_bp.get("/api/system/support-bundle/<identifier>")
@system_bp.get("/api/system/support-bundle/<identifier>/file")
def support_bundle_download(identifier: str) -> Response:
    found = backup_downloads.status(
        _generation_root(), g.account["digest"], identifier, "support_bundle",
    )
    if found is None:
        abort(404)
    status, path = found
    if not request.path.endswith("/file"):
        response = jsonify(status)
    else:
        if status["state"] != "ready" or not path.is_file():
            abort(409)
        response = send_file(path, as_attachment=True, download_name=status["filename"])
        _record_download("support_bundle_downloaded", identifier)
    response.cache_control.no_store = True
    return response


def _record_download(kind: str, identifier: str) -> bool:
    with mutation(g.db):
        saved = g.db.execute(
            "SELECT 1 FROM activity_log WHERE kind=?"
            " AND json_extract(details,'$.download')=?", (kind, identifier),
        ).fetchone()
        if saved is None:
            log_activity(
                g.db, staff_clock().wall_ms, kind, {"download": identifier}, g.account["id"],
            )
    return saved is None


@system_bp.post("/system/device-log")
def download_device_log() -> Response:
    now = staff_clock()
    earliest, latest = device_logs.date_range(g.db, now.wall_ms)
    try:
        first = date.fromisoformat(request.form.get("from", ""))
        last = date.fromisoformat(request.form.get("to", ""))
        if not earliest <= first <= last <= latest:
            raise ValueError
    except ValueError as error:
        note(error)
        return redirect_with_toast("/system#logs", "Choose dates within the last 90 days.",
                                   "error")
    try:
        with export_job.export_slot(_state_root()), TemporaryDirectory(dir=_state_root()) as work:
            file = Path(work) / "device-log.zip"
            with _log_snapshot(g.db):
                device_logs.write(g.db, first, last, file)
            log_activity(g.db, now.wall_ms, "device_log_downloaded",
                         {"from": first.isoformat(), "to": last.isoformat()}, g.account["id"])
            filename = f"echotrace-device-log-{first}-to-{last}.zip"
            response = send_file(file.open("rb"), mimetype="application/zip",
                                 as_attachment=True, download_name=filename)
    except (OSError, sqlite3.Error, export_job.ExportBusy) as error:
        note(error)
        return redirect_with_toast("/system#logs", "The device log couldn’t be prepared.",
                                   "error")
    response.cache_control.no_store = True
    return response


@system_bp.post("/system/activity/download")
def download_activity() -> Response:
    now = staff_clock()
    try:
        with export_job.export_slot(_state_root()):
            made = activity_view.export(g.db, now.wall_ms, request.form.to_dict())
            log_activity(g.db, now.wall_ms, "activity_downloaded",
                         {"from": made.first.isoformat(), "to": made.last.isoformat()},
                         g.account["id"])
    except ValueError as error:
        note(error)
        return redirect_with_toast("/system#logs", str(error), "error")
    except (OSError, sqlite3.Error, export_job.ExportBusy) as error:
        note(error)
        return redirect_with_toast(
            "/system#logs", "The activity couldn’t be prepared. Try again in a moment.", "error",
        )
    response = send_file(
        io.BytesIO(made.content), mimetype="text/csv", as_attachment=True,
        download_name=f"echotrace-activity-{made.first}-to-{made.last}.csv",
    )
    response.cache_control.no_store = True
    return response


@contextmanager
def _log_snapshot(db: sqlite3.Connection) -> Iterator[None]:
    db.execute("BEGIN")
    try:
        yield
    finally:
        db.rollback()


def _imported_logo(url: str) -> tuple[tuple[bytes, str], str]:
    try:
        data, name = pictures.open_picture_url(url, _import_hosts())
        return museum_logo.prepare(io.BytesIO(data), _generation_root()), name or "logo"
    except museum_logo.UnsupportedFormat as error:
        raise museum_logo.AddressError from error
    except pictures.PictureError as error:
        if str(error) == pictures.ADDRESS_ERROR:
            raise museum_logo.AddressError from error
        raise museum_logo.AddressError(str(error)) from error


def _prepared_logo() -> tuple[tuple[bytes, str], str]:
    upload = request.files.get("logo")
    if upload is not None and upload.filename:
        return museum_logo.prepare(upload.stream, _generation_root()), upload.filename
    url = request.form.get("url", "").strip()
    if url:
        return _imported_logo(url)
    raise ValueError("Choose a logo file.")


@system_bp.post("/system/logo/check")
def check_system_logo() -> Response | tuple[Response, int]:
    try:
        prepared, name = _prepared_logo()
        token = museum_logo.stage_prepared(
            _generation_root(), prepared, name, staff_clock().wall_ms,
        )
    except (ValueError, OSError, sqlite3.Error) as error:
        note(error)
        message = (str(error) if isinstance(error, ValueError)
                   else "The hub couldn’t read this logo. Try again.")
        field = "url" if isinstance(error, museum_logo.AddressError) else "file"
        return jsonify({"error": message, "field": field}), 400
    return jsonify({
        "ready": True, "token": token, "name": name, "size": len(prepared[0]),
    })


@system_bp.get("/system/logo/preview/<token>")
def preview_system_logo(token: str) -> Response:
    try:
        data, media, _ = museum_logo.load_prepared(
            _generation_root(), token, staff_clock().wall_ms,
        )
    except ValueError as error:
        note(error)
        abort(404)
    response = Response(data, mimetype=media)
    response.cache_control.no_store = True
    return response


@system_bp.post("/system/logo/<action>")
def save_system_logo(action: str) -> Response | tuple[Response, int] | tuple[str, int]:
    if action not in ("upload", "import", "remove"):
        abort(404)
    wants_json = request.headers.get("X-Echotrace-Logo") == "1"
    staged = request.form.get("staged", "").strip()
    name = ""
    try:
        if action == "remove":
            prepared = None
        elif staged:
            data, media, stored_name = museum_logo.load_prepared(
                _generation_root(), staged, staff_clock().wall_ms,
            )
            prepared = (data, media)
            name = request.form.get("logo_name", "").strip() or stored_name
        else:
            prepared, name = _prepared_logo()
        changed = museum_logo.change(
            g.db, _assets_root(), prepared, g.account["id"], staff_clock(), name=name,
        )
        if staged:
            museum_logo.discard_prepared(_generation_root(), staged)
    except (ValueError, OSError, sqlite3.Error) as error:
        note(error)
        message = (str(error) if isinstance(error, ValueError)
                   else "The hub couldn’t save the logo. Try again.")
        if wants_json:
            return jsonify({"error": message}), 400
        return render_system("logo", message), 400
    destination = "/system#museum-settings"
    wording = (
        "Logo removed. Print new cards in Visitor Cards."
        if action == "remove"
        else "Logo updated. Print new cards in Visitor Cards."
    ) if changed else ""
    if wants_json:
        response = jsonify({"redirect": destination})
        if wording:
            _set_toast(response, wording)
        return response
    if changed:
        return redirect_with_toast(destination, wording)
    return redirect(destination)


@system_bp.post("/system/update-check")
def check_software_update() -> Response:
    try:
        update_check.check(_state_root(), staff_clock().wall_ms, force=True)
    except OSError as error:
        note(error)
        return redirect_with_toast(
            "/system#hub-settings", "The hub couldn’t check for an update. Try again.", "error",
        )
    return redirect("/system#hub-settings")


def _update_ticket() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(_session_value(), salt="echotrace-update")


RELEASES_PAGE = "the echotrace releases page on GitHub"


def update_refusal(filename: str, error: BaseException) -> str:
    unchanged = "Nothing was changed."
    if isinstance(error, releases.NotNewer):
        which = "the version already on the hub" if error.same else (
            "which is older than the version on the hub"
        )
        return f"{filename} is version {error.version}, {which}. {unchanged}"
    if isinstance(error, (zipfile.BadZipFile, releases.NotAnUpdate)):
        return (
            f"{filename} isn’t an echotrace update file. Download the update file (its name"
            f" starts with echotrace- and ends in .zip) from {RELEASES_PAGE}. {unchanged}"
        )
    if isinstance(error, releases.Untrusted):
        return (
            f"{filename} isn’t signed by echotrace, so the hub won’t install it. Download it"
            f" again from {RELEASES_PAGE}. {unchanged}"
        )
    return (
        f"{filename} is damaged or incomplete. Download it again from {RELEASES_PAGE}."
        f" {unchanged}"
    )


@system_bp.post("/system/update/upload")
def upload_software_update() -> str | tuple[str, int]:
    if installation(g.db)["is_open"]:
        return render_system("update", "Close the exhibit to update."), 409
    upload = request.files.get("release")
    if upload is None or not upload.filename:
        return render_system("update", "Choose an update file."), 400
    filename = "".join(char for char in upload.filename if char.isprintable())[-180:]
    try:
        identifier, version, digest = restore_queue.stage_update(
            _state_root(), upload.stream, filename,
        )
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        note(error)
        return render_system("update", update_refusal(filename, error)), 400
    facts = {
        "version": version, "filename": filename,
        "ticket": _update_ticket().dumps([identifier, version, digest]),
    }
    return render_system(update_facts=facts)


@system_bp.post("/system/update/confirm")
def confirm_software_update() -> Response:
    destination = "/system#hub-settings"
    if installation(g.db)["is_open"]:
        return redirect_with_toast(destination, "Close the exhibit to update.", "error")
    try:
        ticket = request.form.get("ticket", "")
        if ticket:
            identifier, version, digest = _update_ticket().loads(ticket, max_age=1800)
            online = False
        else:
            available = update_check.current(_state_root())
            version = request.form.get("version")
            if not available.available or available.version != version or available.error:
                raise ValueError("The release has changed.")
            identifier, _ = restore_queue.reserve(_state_root())
            online, digest = True, None
        restore_queue.confirm(
            _state_root(), identifier, g.generation_root.name, actor=g.account["id"],
            version=version, sha256=digest, online=online,
        )
    except (BadData, TypeError, ValueError, OSError) as error:
        note(error)
        return redirect_with_toast(
            destination, "The update couldn’t start. Try again.", "error",
        )
    theme = THEME_BY_ACCOUNT[g.account["theme"]]
    return redirect(f"/hub-restarting/{identifier}?theme={theme}")


@system_bp.get("/system/activity")
def system_activity() -> Response | str:
    try:
        entries = activity_view.page(g.db, staff_clock().wall_ms, request.args.to_dict())
    except ValueError as error:
        note(error)
        return redirect_with_toast("/system/activity", str(error), "error")
    return render_template("staff/system_activity.html", active="system", entries=entries)


def _restore_ticket() -> URLSafeTimedSerializer:
    key = _session_value() if g.get("account") else request.cookies.get(CSRF_COOKIE, "")
    return URLSafeTimedSerializer(key, salt="echotrace-restore")


@system_bp.post("/system/restore")
@system_bp.post("/setup/restore")
def restore_inspect() -> Response | str:
    setup = request.path.startswith("/setup/")
    if installation(g.db)["is_open"]:
        return redirect_with_toast(
            "/system#hub-settings", "Close the exhibit before restoring a backup.", "error",
        )
    upload = request.files.get("backup")
    try:
        if upload is None:
            raise RestoreRefused("incomplete")
        identifier, facts = restore_queue.stage(
            _state_root(), upload.stream, None if setup else installation(g.db)["timezone"],
        )
        facts["ticket"] = _restore_ticket().dumps(identifier)
    except RestoreRefused as refused:
        note(refused)
        message = refused_message(refused.reason, refused.backup_version)
    except (ValueError, OSError, KeyError, sqlite3.Error, zipfile.BadZipFile) as error:
        note(error)
        message = refused_message("incomplete")
    else:
        return _setup_response(facts=facts) if setup else render_system(restore_facts=facts)
    if setup:
        return _setup_response(restore_error=message)
    return render_system("restore", message)


@system_bp.get("/system/upload-failed")
def system_upload_failed() -> Response:
    return redirect_with_toast("/system#hub-settings", UPLOAD_FAILED_MESSAGE, "error")


@system_bp.get("/setup/upload-failed")
def setup_upload_failed() -> Response:
    return _setup_response(restore_error=UPLOAD_FAILED_MESSAGE)


@system_bp.post("/system/restore/confirm")
@system_bp.post("/setup/restore/confirm")
def restore_confirm() -> Response:
    if installation(g.db)["is_open"]:
        return redirect_with_toast(
            "/system#hub-settings", "Close the exhibit before restoring a backup.", "error",
        )
    try:
        identifier = _restore_ticket().loads(request.form.get("ticket", ""), max_age=1800)
        if not isinstance(identifier, str):
            raise ValueError("Invalid restore operation.")
        restore_queue.confirm(
            _state_root(), identifier, g.generation_root.name,
            actor=g.account["id"] if g.get("account") else None,
            details=restore_queue.facts(_state_root(), identifier),
        )
    except (BadData, ValueError, OSError) as error:
        note(error)
        if request.path.startswith("/setup/"):
            return _setup_response(restore_error=RESTORE_FAILED_MESSAGE)
        return redirect_with_toast("/system#hub-settings", RESTORE_FAILED_MESSAGE, "error")
    theme = THEME_BY_ACCOUNT[g.account["theme"]] if g.get("account") else "default"
    return redirect(f"/hub-restarting/{identifier}?theme={theme}")


@system_bp.get("/hub-restarting/<identifier>")
def hub_restarting(identifier: str) -> Response | str:
    try:
        status = restore_queue.status(_state_root(), identifier)
    except (ValueError, OSError) as error:
        note(error)
        abort(404)
    if status == "complete":
        return redirect("/login")
    if status == "unknown":
        abort(404)
    operation = restore_queue.operation(_state_root(), identifier)
    facts = restore_queue.facts(_state_root(), identifier)
    is_update = bool(operation.get("version"))
    reason = "update" if is_update else "restore"
    story = str(facts.get("story") or "") if not is_update else _current_story_name()
    g.story_name = story
    started_ms = 0
    try:
        started_ms = int(float(str(operation.get("started", 0))) * 1000)
    except (TypeError, ValueError):
        pass
    theme = request.args.get("theme") == "high-contrast"
    return render_template(
        "staff/hub_restarting.html", restart_status=status, restart_reason=reason,
        restart_version=str(operation.get("version") or ""),
        restart_story=story, restart_made=str(facts.get("made") or ""),
        restart_started_ms=started_ms, software_version=__version__,
        theme="high-contrast" if theme else "default",
    )


def _current_story_name() -> str:
    try:
        generation = Generations(_state_root())
        path = generation.path(generation.selected())
        with closing(connect(path / "hub.db", readonly=True)) as db:
            return _story_name(db)
    except (OSError, ValueError, sqlite3.Error):
        return ""
