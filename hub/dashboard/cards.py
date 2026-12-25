import base64
import io
import sqlite3

import qrcode
from flask import (
    Blueprint,
    abort,
    g,
    jsonify,
    redirect,
    render_template,
    request,
)
from itsdangerous import BadData, URLSafeTimedSerializer
from werkzeug import Response

from hub.dashboard.common import (
    _object_record,
    _published_languages,
    _session_value,
    staff_clock,
)
from hub.dashboard.web_records import note
from hub.db.store import mutation
from hub.services import (
    cards as cards_service,
)
from hub.services import (
    visitor_assets,
)
from hub.services.activity import log_activity
from hub.services.visits import installation

cards_bp = Blueprint("staff_cards", __name__)


def _qr_data_uri(link: str) -> str:
    img = qrcode.make(link, box_size=8, border=4)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


def _default_card_language(
    db: sqlite3.Connection, languages: list[dict[str, str]]
) -> str:
    english = next(
        (language["id"] for language in languages if language["name"] == "English"), None
    )
    if english:
        return english
    row = db.execute(
        "SELECT main_language_id FROM story WHERE id=?", (installation(db)["story_id"],)
    ).fetchone()
    return row["main_language_id"] or ""


@cards_bp.get("/visitor-cards")
def visitor_cards_page() -> Response | str:
    hub = installation(g.db)
    story_id = hub["story_id"]
    if story_id is None:
        return redirect("/")
    all_cards = cards_service.cards(g.db, story_id)
    if not all_cards:
        return redirect("/")
    selected = next(
        (c for c in all_cards if c.object_id == request.args.get("card")), all_cards[0]
    )
    prefs = g.db.execute(
        "SELECT template, language_id FROM card_preferences WHERE story_id=?",
        (story_id,),
    ).fetchone()
    languages = _published_languages(g.db)
    card_options = [
        {
            "value": c.object_id,
            "label": c.name,
            "sub": c.location,
            "find": f"{c.name} {c.location}",
            "detail": " · ".join(
                m for m, on in (("Edited", c.edited), ("To print", c.to_print)) if on
            )
            or None,
        }
        for c in all_cards
    ]
    language_options = [
        {"value": language["id"], "label": language["name"]} for language in languages
    ]
    chosen_language = (prefs["language_id"] if prefs else None) or _default_card_language(
        g.db, languages
    )
    font_texts = [
        g.story_name or "", selected.name, selected.location, selected.heading,
        selected.wifi_instructions, hub["wifi_name"],
        *(language["name"] for language in languages),
    ]
    font_faces_css = visitor_assets.font_faces_css(
        visitor_assets.fonts_for_public(font_texts), "/visitor-media/fonts"
    )
    return render_template(
        "staff/visitor_cards.html",
        active="visitor-cards",
        cards=all_cards,
        card_options=card_options,
        selected=selected,
        settings_receipt=_card_settings_receipt(),
        card_copy=cards_service.language_copy(g.db, prefs["language_id"] if prefs else None)[2],
        language_options=language_options,
        position=all_cards.index(selected) + 1,
        total=len(all_cards),
        prev_id=all_cards[all_cards.index(selected) - 1].object_id
        if all_cards.index(selected)
        else None,
        next_id=all_cards[all_cards.index(selected) + 1].object_id
        if all_cards.index(selected) + 1 < len(all_cards)
        else None,
        template=prefs["template"] if prefs else "A",
        languages=languages,
        card_language=prefs["language_id"] if prefs else None,
        default_card_language=_default_card_language(g.db, languages),
        qr_png=_qr_data_uri(selected.link),
        wifi_name=hub["wifi_name"],
        logo_digest=hub["logo_digest"] or "",
        changed_count=len(cards_service.to_print_cards(g.db, story_id)),
        heading_limit=cards_service.HEADING_LIMIT,
        card_language_name=next(
            (language["name"] for language in languages if language["id"] == chosen_language),
            "",
        ),
        default_headings=cards_service.DEFAULT_HEADINGS,
        open_print_menu=request.args.get("print") == "menu",
        font_faces_css=font_faces_css,
    )


def _card_settings_receipt() -> str:
    row = g.db.execute(
        "SELECT template,language_id FROM card_preferences WHERE story_id=?",
        (installation(g.db)["story_id"],),
    ).fetchone()
    language = row["language_id"] if row else None
    copy = cards_service.language_copy(g.db, language)[2]
    return cards_service.settings_version(row["template"] if row else "A", language, copy)


@cards_bp.post("/visitor-cards/heading")
@cards_bp.post("/visitor-cards/default-heading")
def save_card_heading() -> Response | tuple[Response, int]:
    object_id = request.form.get("object_id", "")
    _object_record(object_id)
    heading = request.form.get("heading", "")
    if len(heading) > cards_service.HEADING_LIMIT:
        over = len(heading) - cards_service.HEADING_LIMIT
        return jsonify(ok=False, error=f"{over} characters too many."), 400
    with mutation(g.db):
        current = cards_service.card(g.db, object_id)
        if current is None or request.form.get("version") != current.fingerprint:
            return jsonify(ok=False, error="This card changed. Reload it before saving."), 409
        if request.path.endswith("/default-heading"):
            cards_service.use_default_heading(g.db, object_id, staff_clock())
        elif not heading.strip():
            return jsonify(ok=False, error="Enter a heading before saving."), 400
        else:
            cards_service.save_heading(g.db, object_id, heading, staff_clock())
        saved = cards_service.card(g.db, object_id)
        assert saved is not None
        if saved.heading != current.heading:
            _log_card_change("card_heading_changed", {"object": object_id})
        return jsonify(ok=True, version=saved.fingerprint)


def _all_cards_settings(story_id: str) -> tuple[str, str]:
    row = g.db.execute(
        "SELECT template,language_id FROM card_preferences WHERE story_id=?", (story_id,),
    ).fetchone()
    if row is None:
        return "A", _default_card_language(g.db, _published_languages(g.db))
    return row["template"], row["language_id"] or _default_card_language(
        g.db, _published_languages(g.db)
    )


def _log_card_change(kind: str, details: dict[str, object]) -> None:
    log_activity(g.db, staff_clock().wall_ms, kind, details, actor_id=g.account["id"])


@cards_bp.post("/visitor-cards/settings")
def save_card_settings() -> Response | tuple[Response, int]:
    template = request.form.get("template", "A")
    if template not in ("A", "B", "C"):
        return jsonify(ok=False, error="Unknown template."), 400
    language_id = request.form.get("language_id") or None
    with mutation(g.db):
        if request.form.get("version") != _card_settings_receipt():
            return jsonify(ok=False, error="These settings changed. Reload before saving."), 409
        if language_id is not None and not any(
            language["id"] == language_id for language in _published_languages(g.db)
        ):
            return jsonify(ok=False, error="Unknown card language."), 400
        story = installation(g.db)["story_id"]
        if story is None:
            abort(409)
        before = _all_cards_settings(story)
        cards_service.save_settings(g.db, story, template, language_id, staff_clock())
        after = _all_cards_settings(story)
        for kind, old, new in zip(
            ("card_template_changed", "card_language_changed"), before, after, strict=True,
        ):
            if old != new:
                _log_card_change(kind, {"old": old, "new": new})
    return jsonify(ok=True)


@cards_bp.post("/visitor-cards/language-copy")
def save_card_copy() -> Response | tuple[Response, int]:
    with mutation(g.db):
        if request.form.get("version") != _card_settings_receipt():
            return jsonify(ok=False, error="These settings changed. Reload before saving."), 409
        language_id = request.form.get("language_id", "")
        before = cards_service.language_copy(g.db, language_id)
        try:
            cards_service.save_language_copy(
                g.db, language_id,
                request.form.get("whisper_heading", "").strip(),
                request.form.get("mystery_heading", "").strip(),
                request.form.get("wifi_instructions", "").strip(), staff_clock(),
                request.form.get("reading_line", "").strip(),
                request.form.get("place_token_line", "").strip(),
            )
        except cards_service.CopyError as error:
            note(error)
            return jsonify(ok=False, error=str(error), field=error.field), 400
        except ValueError as error:
            note(error)
            return jsonify(ok=False, error=str(error)), 400
        if cards_service.language_copy(g.db, language_id) != before:
            _log_card_change("card_wording_changed", {"language": language_id})
    return jsonify(ok=True)


def _print_signer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(_session_value(), salt="visitor-card-print")


@cards_bp.post("/visitor-cards/printed")
def mark_cards_printed() -> Response | tuple[Response, int]:
    try:
        job = _print_signer().loads(request.form.get("job", ""), max_age=1800)
    except BadData as error:
        note(error)
        return jsonify(ok=False, error="Open a fresh print sheet and try again."), 409
    with mutation(g.db):
        if job["story"] != installation(g.db)["story_id"]:
            return jsonify(ok=False, error="The story changed. Open a fresh print sheet."), 409
        count = cards_service.mark_printed(
            g.db, list(job["cards"]), staff_clock(), expected=job["cards"],
        )
    return jsonify(ok=True, marked=count)


def _cannot_print(reason: str) -> tuple[str, int]:
    g.db.rollback()
    return render_template("staff/cannot_print.html", active="visitor-cards", reason=reason), 409


@cards_bp.get("/visitor-cards/print")
def print_cards_sheet() -> str | tuple[str, int]:
    g.db.execute("BEGIN")
    hub = installation(g.db)
    story_id = hub["story_id"]
    all_cards = cards_service.cards(g.db, story_id) if story_id else []
    scope = request.args.get("scope", "this")
    if scope == "all":
        targets = all_cards
    elif scope == "changed":
        targets = [c for c in all_cards if c.to_print]
    elif scope == "this":
        targets = [c for c in all_cards if c.object_id == request.args.get("card")]
    else:
        abort(400)
    if not targets:
        abort(404)
    if any(not c.heading or not c.wifi_instructions for c in targets):
        return _cannot_print("Add the card headings and Wi-Fi instructions before printing.")
    if not hub["wifi_name"]:
        return _cannot_print(
            "Set the Wi-Fi network name in System › Museum settings before printing.",
        )
    prefs = g.db.execute(
        "SELECT template FROM card_preferences WHERE story_id=?", (story_id,)
    ).fetchone()
    job = _print_signer().dumps({
        "story": story_id, "cards": {c.object_id: c.fingerprint for c in targets},
    })
    font_texts = [
        g.story_name or "", hub["wifi_name"],
        *(
            value
            for card in targets
            for value in (
                card.name, card.location, card.heading, card.wifi_instructions
            )
        ),
    ]
    font_faces_css = visitor_assets.font_faces_css(
        visitor_assets.fonts_for_public(font_texts), "/visitor-media/fonts"
    )
    return render_template(
        "staff/print_cards.html", cards=targets, template=prefs["template"] if prefs else "A",
        wifi_name=hub["wifi_name"], logo_digest=hub["logo_digest"] or "",
        qr_pngs={c.public_id: _qr_data_uri(c.link) for c in targets},
        paper=hub["paper"] or "Letter", job=job, font_faces_css=font_faces_css,
    )
