from urllib.parse import quote
from uuid import uuid4

from flask import Blueprint, g, jsonify, redirect, render_template, request
from werkzeug import Response

from hub.dashboard.common import (
    ADMINISTRATORS_ONLY,
    _published_languages,
    _set_toast,
    redirect_with_toast,
    staff_clock,
)
from hub.dashboard.web_records import note
from hub.db.store import mutation
from hub.services import (
    pairing,
    routine_checks,
)
from hub.services.tokens import TokenError, Tokens
from hub.services.visits import installation

tokens_bp = Blueprint("staff_tokens", __name__)


@tokens_bp.get("/tokens")
def tokens_page() -> str:
    tokens = Tokens(g.db)
    rows = tokens.rows(staff_clock())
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


@tokens_bp.get("/tokens/register")
def token_register_page() -> str:
    tokens = Tokens(g.db)
    now = staff_clock()
    return render_template(
        "staff/token_register.html",
        active="tokens",
        beacons=tokens.heard_beacons(now),
        recent=tokens.registered_today(now),
        next_number=tokens.next_number(now),
    )


@tokens_bp.get("/api/tokens/check")
def token_check() -> Response:
    result = Tokens(g.db).checks(request.args.get("number", ""))
    return jsonify(result)


@tokens_bp.get("/api/tokens/tag")
def token_tag() -> Response:
    read = pairing.tag_read(g.db, request.args.get("attempt", ""))
    return jsonify(read or {"tag": None, "object": None})


@tokens_bp.post("/tokens/register/attempt")
def token_register_attempt() -> Response:
    return jsonify({"attempt": pairing.begin(g.db, request.form.get("beacon"), staff_clock())})


@tokens_bp.post("/tokens/check-out")
def token_check_out() -> Response | tuple[Response, int]:
    number = request.form.get("check-out-number", "").strip()
    language = request.form.get("language", "")
    dashboard_action = request.form.get("surface") == "dashboard"
    if not number:
        message = "Enter a token number."
        if dashboard_action:
            return jsonify({"code": "number", "message": message}), 409
        return redirect_with_toast("/tokens", message, "error")
    try:
        with mutation(g.db):
            name = next((row["name"] for row in _published_languages(g.db)
                         if row["id"] == language), None)
            if name is None:
                raise TokenError("language", "Choose a published language.")
            tokens = Tokens(g.db)
            tokens.check_out(number, language, str(uuid4()), routine_checks.staff_moment(g.db))
            row = tokens.find(number)
            if row is not None:
                number = row["number"]
    except TokenError as refusal:
        note(refusal)
        if dashboard_action:
            return jsonify({"code": refusal.code, "message": refusal.message}), 409
        return redirect(f"/tokens?check-out={quote(number)}")
    message = f"Token {number} checked out in {name}."
    return jsonify({"message": message}) if dashboard_action else redirect_with_toast(
        "/tokens", message,
    )


@tokens_bp.post("/tokens/check-in")
def token_check_in() -> Response | tuple[Response, int]:
    number = request.form.get("check-in-number", "").strip()
    dashboard_action = request.form.get("surface") == "dashboard"
    if not number:
        message = "Enter a token number."
        if dashboard_action:
            return jsonify({"code": "number", "message": message}), 409
        return redirect_with_toast("/tokens", message, "error")
    tokens = Tokens(g.db)
    try:
        with mutation(g.db):
            if tokens.at_desk(number):
                hit = tokens.checks(number)["check-in"]
                if dashboard_action:
                    return jsonify(hit), 409
                return redirect(f"/tokens?check-in={quote(number)}")
            tokens.check_in(number, str(uuid4()), routine_checks.staff_moment(g.db))
            row = tokens.find(number)
            if row is not None:
                number = row["number"]
    except TokenError as refusal:
        note(refusal)
        if dashboard_action:
            return jsonify({"code": refusal.code, "message": refusal.message}), 409
        return redirect(f"/tokens?check-in={quote(number)}")
    kept = request.form.get("keep", "").strip()
    location = (
        f"/tokens?keep={quote(kept)}&language={quote(request.form.get('language', ''))}"
        if kept
        else "/tokens"
    )
    message = f"Token {number} checked in and is ready for the next visitor."
    return jsonify({"message": message}) if dashboard_action else redirect_with_toast(
        location, message,
    )


@tokens_bp.post("/tokens/mark-lost")
def token_mark_lost() -> Response:
    number = request.form.get("number", "").strip()
    try:
        with mutation(g.db):
            Tokens(g.db).mark_lost(
                number, str(uuid4()), routine_checks.staff_moment(g.db), g.account["id"],
            )
    except TokenError as refusal:
        note(refusal)
        return redirect_with_toast("/tokens", refusal.message, "error")
    return redirect_with_toast("/tokens", f"Token {number} marked lost.")


@tokens_bp.post("/tokens/retire")
def token_retire() -> Response:
    if g.account["role"] != "administrator":
        return Response(ADMINISTRATORS_ONLY, status=403)
    number = request.form.get("number", "").strip()
    try:
        with mutation(g.db):
            Tokens(g.db).retire(
                number, str(uuid4()), routine_checks.staff_moment(g.db), g.account["id"],
            )
    except TokenError as refusal:
        note(refusal)
        return redirect_with_toast("/tokens", refusal.message, "error")
    return redirect_with_toast("/tokens", f"Token {number} retired.")


@tokens_bp.post("/tokens/register")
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
            Tokens(g.db).register(number, beacon, tag, staff_clock(), g.account["id"])
    except TokenError as refusal:
        note(refusal)
        return jsonify({"ok": False, "field": refusal.code, "error": refusal.message}), 400
    response = jsonify({"ok": True})
    _set_toast(response, f"Token {number} registered.")
    return response
