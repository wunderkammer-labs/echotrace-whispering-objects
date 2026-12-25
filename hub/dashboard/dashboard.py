import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID, uuid4

from flask import Blueprint, abort, current_app, g, jsonify, render_template, request
from itsdangerous import BadData, URLSafeTimedSerializer
from werkzeug import Response

from hub.dashboard.common import (
    _assets_root,
    _published_languages,
    _session_value,
    _set_toast,
    session_digest,
    staff_clock,
)
from hub.dashboard.dashboard_view import cards as dashboard_cards
from hub.dashboard.routine_view import close_cards, object_checks, open_copy
from hub.dashboard.web_records import note
from hub.services import (
    routine_actions,
    routine_checks,
)
from hub.services.issue_rows import clock
from hub.services.issues import open_issues
from hub.services.node_faults import object_fault
from hub.services.operation_snapshot import close_snapshot, dashboard_snapshot
from hub.services.time import Moment
from hub.services.tokens import Tokens
from hub.services.visits import installation

dashboard_bp = Blueprint("staff_dashboard", __name__)


@dashboard_bp.get("/")
def dashboard() -> str:
    options = _published_languages(g.db)
    selected = Tokens(g.db).main_language()
    options.sort(key=lambda item: item["id"] != selected)
    objects = g.db.execute(
        "SELECT o.id,o.name,o.location,o.role,a.node_id FROM object o"
        " LEFT JOIN object_node a ON a.object_id=o.id"
        " WHERE o.story_id=? AND o.removed_ms IS NULL ORDER BY o.position,o.id",
        (installation(g.db)["story_id"],),
    ).fetchall()
    language_options = [{
        "value": item["id"], "label": item["name"],
        "detail": "Main language" if item["id"] == selected else "",
    } for item in options]
    return render_template(
        "staff/dashboard.html", active="dashboard", cards=_dashboard_cards(),
        main_language=selected,
        language_groups=[("", language_options)],
        dashboard_health=_dashboard_health(g.db),
        object_options=[{
            "value": row["id"], "label": row["name"],
            "find": f"{row['name']} {row['location']}", "disabled": row["node_id"] is None,
            "detail": "Unassigned" if row["node_id"] is None else row["location"],
        } for row in objects],
    )


def _dashboard_cards() -> list[tuple[str, str, str]]:
    now = staff_clock()
    if not g.state["has_story"]:
        return [
            ("Tokens out", "0", "No visitors yet"),
            ("Whispers heard", "0", "No visitors yet"),
            ("Conclusions reached", "0", "No visitors yet"),
            ("Last whisper", "None yet", "No visitors yet"),
        ]
    return dashboard_cards(
        dashboard_snapshot(g.db, now), now, installation(g.db)["timezone"],
        g.state["opened_since"], g.state["open"], g.state["closed_since"],
    )


def _missed(db: sqlite3.Connection, object_id: str) -> str:
    row = db.execute("SELECT role FROM object WHERE id=?", (object_id,)).fetchone()
    return "who place a token hear nothing" if row and row["role"] == "mystery" else (
        "near it hear nothing"
    )


def _dashboard_health(db: sqlite3.Connection) -> str:
    issues = open_issues(db, limit=3)
    fixes = [item for item in issues if item.level == "fix_now"]
    if len(fixes) == 1 and fixes[0].object_name:
        name = fixes[0].object_name
        if fixes[0].kind == "not_responding":
            object_id = fixes[0].object_id
            fault = object_fault(db, object_id) if object_id else None
            if object_id and fault is not None:
                return f"{name} {fault.problem}, so visitors {_missed(db, object_id)}."
            return f"{name} is silent, so visitors near it hear nothing."
        if fixes[0].kind == "unassigned":
            return f"{name} has no node, so visitors near it hear nothing."
        if fixes[0].kind == "missing_content":
            return f"{name} is missing a file, so visitors hear nothing there."
    if len(fixes) == 1 and fixes[0].kind == "hub_unreachable":
        return "The hub can’t reach the objects, so visitors hear nothing."
    return "" if fixes else "Everything is running."


@dashboard_bp.get("/api/dashboard")
def dashboard_status() -> Response:
    return jsonify({"cards": _dashboard_cards(), "open": g.state["open"]})


@dashboard_bp.get("/routines/<kind>-exhibit")
def exhibit_routine(kind: str) -> str:
    _require_routine(kind)
    return render_template(
        "staff/routine.html", active=f"{kind}-exhibit", kind=kind,
        **_routine_content(kind, None),
    )


@dashboard_bp.post("/routines/<kind>-exhibit/check")
def exhibit_check(kind: str) -> Response | tuple[Response, int]:
    _require_routine(kind)
    try:
        request_id = str(UUID(request.form.get("request", "")))
        key = routine_checks.start(
            g.db, kind, g.account["id"], session_digest(_session_value()),
            request_id=request_id,
        )
    except ValueError as error:
        note(error)
        return jsonify({"state": "interrupted"}), 409
    return jsonify({"batch": key})


@dashboard_bp.get("/api/routines/<kind>-exhibit/status/<batch>")
def exhibit_check_status(kind: str, batch: str) -> Response | tuple[Response, int]:
    _require_routine(kind)
    try:
        with _routine_read():
            now = routine_checks.hub_moment(g.db)
            check = routine_checks.owned_batch(
                g.db, kind, batch, g.account["id"], session_digest(_session_value()), now,
            )
            content = _routine_content(kind, check, now)
            html = render_template(f"staff/routine_{kind}.html", **content)
            checked_at = ""
            if check["completed_ms"] is not None:
                checked_ms = now.wall_ms - (now.mono_ms - check["completed_ms"])
                checked_at = clock(checked_ms, installation(g.db)["timezone"])
    except routine_checks.InterruptedCheck as error:
        note(error)
        return jsonify({"state": "interrupted"}), 409
    return jsonify({
        "html": html, "complete": check["completed_ms"] is not None, "proof": content["proof"],
        "checked_at": checked_at,
    })


@dashboard_bp.post("/routines/<kind>-exhibit/confirm")
def exhibit_confirm(kind: str) -> Response | tuple[Response, int]:
    _require_routine(kind)
    try:
        batch, operation, outcome = _routine_signer().loads(request.form.get("proof", ""))
        intent = routine_actions.Confirmation(
            batch, operation, g.account["id"], session_digest(_session_value()), outcome,
        )
        if kind == "open":
            routine_actions.confirm_open(g.db, intent, _assets_root())
            message = ""
        else:
            routine_actions.confirm_close(g.db, intent)
            message = "Exhibit closed for the day."
    except (BadData, routine_checks.InterruptedCheck) as error:
        note(error)
        return jsonify({"state": "interrupted"}), 409
    except routine_actions.ChangedOutcome as error:
        note(error)
        return jsonify({"state": "changed"}), 409
    except (sqlite3.Error, ValueError):
        current_app.logger.exception("Exhibit routine confirmation failed")
        return jsonify({"state": "failed"}), 503
    response = jsonify({"location": "/"})
    if message:
        _set_toast(response, message)
    return response


def _require_routine(kind: str) -> None:
    if kind not in ("open", "close"):
        abort(404)


def _routine_signer() -> URLSafeTimedSerializer:
    kind = (request.view_args or {}).get("kind")
    return URLSafeTimedSerializer(_session_value(), salt=f"exhibit-routine:{kind}")


@contextmanager
def _routine_read() -> Iterator[None]:
    g.db.execute("SAVEPOINT routine_read")
    try:
        yield
    finally:
        g.db.execute("RELEASE routine_read")


def _routine_content(
    kind: str, batch: sqlite3.Row | None, now: Moment | None = None,
) -> dict[str, object]:
    state = g.state
    instant = now or staff_clock()
    timezone = installation(g.db)["timezone"]
    result: dict[str, object] = {"proof": "", "unavailable": "", "checks": {}}
    if kind == "open":
        opening = routine_actions.opening(g.db, batch, _assets_root())
        outcome = "anyway" if opening.anyway else "normal"
        if batch is not None and opening.allowed and not state["open"]:
            result["proof"] = _routine_signer().dumps((batch["id"], str(uuid4()), outcome))
        checks = {
            row.id: object_checks(row, instant, timezone, opening.main_language)
            for row in opening.objects
        }
        return {**result, "view": opening, "checks": checks, "copy": open_copy(
            opening, state["open"], state["opened_since"], instant, timezone,
        )}
    if not state["open"]:
        return result
    closing = routine_actions.closing(g.db, batch, now) if batch is not None and now else None
    snapshot = close_snapshot(g.db, instant)
    result.update(close_cards(
        snapshot, state["opened_since"], closing, instant, timezone,
    ), view=closing)
    if closing is not None and closing.complete and batch is not None:
        result["proof"] = _routine_signer().dumps((batch["id"], str(uuid4()), closing.outcome))
        if closing.could_not_check:
            names = ", ".join(closing.could_not_check)
            result["unavailable"] = (
                f"Couldn’t check {names}. "
                "Closing uses the sightings from the objects that answered."
            )
    return result


@dashboard_bp.get("/issues")
def issues_page() -> str:
    return render_template("staff/issues.html", active="issues")


@dashboard_bp.get("/api/status")
def status() -> Response:
    return jsonify(
        {
            "badge": g.state["badge"],
            "issues_summary": g.state["issues_summary"],
            "issues_html": render_template("staff/issue_list.html"),
        }
    )
