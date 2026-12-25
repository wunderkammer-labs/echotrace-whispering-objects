import io
import logging
import secrets
import sqlite3
from typing import cast
from uuid import UUID, uuid4

from flask import Blueprint, abort, g, jsonify, render_template, request, send_file
from werkzeug import Response

from hub.dashboard.common import (
    _assets_root,
    _generation_root,
    _import_hosts,
    _object_record,
    _storage_percent,
    redirect_with_toast,
    staff_clock,
)
from hub.dashboard.web_records import note
from hub.db.store import mutation
from hub.services import (
    authoring,
    content,
    pictures,
    staff_tests,
    staging,
    visitor_assets,
    visitor_pages,
)
from hub.services import (
    cards as cards_service,
)
from hub.services.activity import log_activity
from hub.services.assets import asset_path
from hub.services.issue_rows import Context, describe
from hub.services.issues import open_issues
from hub.services.settings import MYSTERY_VOLUME_START
from hub.services.visits import installation

objects_bp = Blueprint("staff_objects", __name__)
LOGGER = logging.getLogger("hub.dashboard.staff")
PICTURE_STAGE_TTL_MS = 30 * 60 * 1000
AUDIO_STAGE_TTL_MS = 30 * 60 * 1000
OBJECT_ROLES = ("whisper", "mystery")
OBJECT_FIELDS = ("name", "location", "catalogue_number")
BEHAVIOR_FIELDS = ("notice_m", "lean_m", "listen_cm", "volume", "light")
OBJECT_PURPOSES = {"whisper": ("whisper", "prompt"), "mystery": ("conclusion", "general")}
OBJECT_PAGE = {
    "whisper": {
        "title": "Add whispering object",
        "description": "An object that plays a whisper.",
        "sections": (
            ("details", "Object details", "Details"),
            ("whisper", "Object whisper", "Whisper"),
            ("prompt", "Object prompt", "Prompt"),
            ("behavior", "Object behavior", "Behavior"),
            ("node", "Node", "Node"),
        ),
    },
    "mystery": {
        "title": "Add Mystery Object",
        "description": "Gives the conclusion. One per story.",
        "sections": (
            ("details", "Object details", "Details"),
            ("conclusion", "Conclusion", "Conclusion"),
            ("completion", "Completion rule", "Completion"),
            ("prompt", "General prompt", "Prompt"),
            ("node", "Node", "Node"),
        ),
    },
}


def _behavior_form_values(db: sqlite3.Connection, object_id: str | None) -> dict[str, str]:
    defaults = db.execute("SELECT * FROM object_defaults WHERE id=1").fetchone()
    override = (
        db.execute("SELECT * FROM object_override WHERE object_id=?", (object_id,)).fetchone()
        if object_id
        else None
    )

    def chosen(column: str, fallback: int) -> int:
        value = override[column] if override else None
        return fallback if value is None else int(value)

    volume = chosen("volume", defaults["volume"])
    if volume is None:
        volume = 70
    return {
        "notice_m": f"{chosen('notice_mm', defaults['notice_mm']) / 1000:g}",
        "lean_m": f"{chosen('lean_mm', defaults['lean_mm']) / 1000:g}",
        "listen_cm": f"{chosen('listen_mm', defaults['listen_mm']) / 10:g}",
        "volume": str(volume),
        "light": "on" if chosen("light", defaults["light"]) else "off",
    }


def _behavior_defaults(defaults: sqlite3.Row) -> dict[str, dict[str, str]]:
    volume = defaults["volume"] if defaults["volume"] is not None else 70
    notice = f"{defaults['notice_mm'] / 1000:g}"
    lean = f"{defaults['lean_mm'] / 1000:g}"
    listen = f"{defaults['listen_mm'] / 10:g}"
    light = "on" if defaults["light"] else "off"
    return {
        "distances": {
            "notice_m": notice,
            "lean_m": lean,
            "listen_cm": listen,
            "display": f"{notice} m · {lean} m · {listen} cm",
        },
        "volume": {"volume": str(volume), "display": f"{volume}%"},
        "light": {"light": light, "display": light.capitalize()},
    }


def _behavior_status(
    behavior: dict[str, str], meta: dict[str, dict[str, str]]
) -> dict[str, bool | str]:
    status: dict[str, bool | str] = {}
    for group in ("distances", "volume", "light"):
        keys = [key for key in meta[group] if key != "display"]
        changed = any(behavior[key] != meta[group][key] for key in keys)
        status[group] = (
            f"Set for this object (default {meta[group]['display']})."
            if changed
            else "Using the System default."
        )
        status[f"{group}_changed"] = changed
    return status


def _node_options(
    db: sqlite3.Connection, object_id: str | None, role: str
) -> list[sqlite3.Row]:
    return db.execute(
        "SELECT n.id, o.name AS held_by FROM node n"
        " LEFT JOIN object_node a ON a.node_id=n.id AND EXISTS ("
        "   SELECT 1 FROM object held WHERE held.id=a.object_id AND held.removed_ms IS NULL"
        "   AND held.id != ?)"
        " LEFT JOIN object o ON o.id=a.object_id"
        " WHERE n.revoked=0 AND n.role IN (?, 'combined') ORDER BY n.id",
        (object_id or "", role),
    ).fetchall()


def _completion_submitted() -> dict[str, object]:
    return {
        "mode": request.form.get("completion_mode"),
        "raw": request.form.get("completion_count", ""),
        "chosen": set(request.form.getlist("completion_whisper")),
    }


def _completion_view(
    role: str, submitted: dict[str, object] | None = None
) -> dict[str, object] | None:
    if role != "mystery":
        return None
    story_id = installation(g.db)["story_id"]
    view = authoring.completion_view(g.db, story_id) if story_id else {
        "mode": "every",
        "count": None,
        "chosen": set(),
        "whispers": [],
    }
    mode = str(view["mode"])
    count = cast(int | None, view["count"])
    chosen = cast(set[str], view["chosen"])
    whispers = cast(list[dict[str, str]], view["whispers"])
    raw = "" if count is None else str(count)
    if submitted is not None:
        mode = str(submitted["mode"]) if submitted["mode"] else mode
        raw = str(submitted["raw"])
        chosen = cast(set[str], submitted["chosen"])
    return {
        "mode": mode,
        "count": count if mode == "count" else None,
        "raw": raw,
        "chosen": chosen,
        "whispers": whispers,
        "total": len(whispers),
    }


def _mystery_volume(object_id: str | None, submitted: str | None) -> str:
    if submitted is not None:
        return submitted
    if object_id:
        stored = g.db.execute(
            "SELECT volume FROM object_override WHERE object_id=?", (object_id,)
        ).fetchone()
        if stored and stored["volume"] is not None:
            return str(stored["volume"])
    return str(MYSTERY_VOLUME_START)


def _object_add_page(
    role: str,
    form: dict[str, str],
    errors: dict[str, list[str]],
    behavior: dict[str, str] | None = None,
    completion: dict[str, object] | None = None,
    page_error: str | None = None,
    volume: str | None = None,
) -> str:
    story_id = installation(g.db)["story_id"]
    defaults = g.db.execute("SELECT * FROM object_defaults WHERE id=1").fetchone()
    meta = _behavior_defaults(defaults)
    draft = _draft_key(new=True)
    return render_template(
        "staff/object_add.html",
        draft=draft,
        active="story",
        role=role,
        page=OBJECT_PAGE[role],
        tabs=[(section[0], section[2]) for section in OBJECT_PAGE[role]["sections"]],
        form=form,
        errors=errors,
        page_error=page_error,
        operation=secrets.token_hex(16),
        behavior=behavior or _behavior_form_values(g.db, None),
        behavior_defaults=meta,
        behavior_status=_behavior_status(behavior or _behavior_form_values(g.db, None), meta),
        nodes=_node_options(g.db, None, role),
        node_current="",
        tables={
            purpose: content.language_rows(g.db, story_id, purpose)
            for purpose in OBJECT_PURPOSES[role]
        },
        completion=completion if completion is not None else _completion_view(role),
        volume=volume if volume is not None else _mystery_volume(None, None),
        staged=_staged_add_map(role, draft),
        picture_stage=_staged_picture_view(role, draft),
        picture_base=_picture_base(role),
        content_base=_add_content_base(role),
        defaults=defaults,
    )


@objects_bp.get("/story/objects/new/<role>")
def object_add_page(role: str) -> Response | str:
    if role not in OBJECT_ROLES:
        abort(404)
    return _object_add_page(role, {key: "" for key in OBJECT_FIELDS}, {})


def _behavior_form() -> dict[str, str] | None:
    submitted = {key: request.form.get(key) for key in BEHAVIOR_FIELDS}
    if not any(value is not None for value in submitted.values()):
        return None
    return {key: value or "" for key, value in submitted.items()}


@objects_bp.post("/story/objects/new/<role>")
def object_add(role: str) -> Response | str:
    if role not in OBJECT_ROLES:
        abort(404)
    form = {key: request.form.get(key, "") for key in OBJECT_FIELDS}
    form["picture_description"] = request.form.get("picture_description", "").strip()
    selected_picture = request.form.get("staged_picture", "")
    if selected_picture and not form["picture_description"]:
        return _object_add_page(
            role, form,
            {"picture_description": ["Write an image description before using the picture."]},
        )
    behavior_form = None if role == "mystery" else _behavior_form()
    completion = None
    volume = None
    submitted = None
    shown_volume = _mystery_volume(None, request.form.get("volume"))
    if role == "mystery":
        submitted = _completion_submitted()
        try:
            completion = authoring.checked_completion(
                g.db,
                request.form.get("completion_mode", ""),
                request.form.get("completion_count", ""),
                request.form.getlist("completion_whisper"),
            )
            volume = authoring.checked_volume(request.form.get("volume"))
        except authoring.CompletionError as error:
            note(error)
            if error.field == "completion_mode":
                return _object_add_page(
                    role, form, {}, behavior_form,
                    completion=_completion_view(role, submitted),
                    page_error=str(error), volume=shown_volume,
                )
            return _object_add_page(
                role, form, {error.field: [str(error)]}, behavior_form,
                completion=_completion_view(role, submitted), volume=shown_volume,
            )
        except authoring.AuthoringError as error:
            note(error)
            return _object_add_page(
                role, form, {"volume": [str(error)]}, behavior_form,
                completion=_completion_view(role, submitted), volume=shown_volume,
            )
    attachments: tuple[object, ...] = ()
    audio = tuple(sorted(request.form.getlist("staged_audio")))
    transcripts = tuple(sorted(request.form.getlist("staged_transcript")))
    if audio or transcripts or selected_picture:
        attachments = (audio, transcripts, selected_picture, form["picture_description"])

    def install_attachments(object_id: str) -> None:
        _install_staged_content(object_id, role)
        if selected_picture:
            row = _selected_picture(role)
            if row is not None:
                _commit_picture(object_id, row, form["picture_description"])

    try:
        with mutation(g.db):
            object_id = authoring.create_object(
                g.db,
                draft=authoring.ObjectDraft(
                    role=role,
                    name=form["name"],
                    location=form["location"],
                    catalogue_number=form["catalogue_number"],
                    behavior_form=behavior_form,
                    node_id=request.form.get("node_id") or "",
                    completion=completion,
                    volume=volume,
                ),
                operation=request.form.get("operation", ""),
                attachments=attachments,
                install_attachments=install_attachments,
                actor_id=g.account["id"],
                now=staff_clock(),
            )
            cards_service.sync_reminder(g.db, staff_clock())
    except (authoring.AuthoringError, authoring.CompletionError, content.ContentError) as error:
        note(error)
        if str(error) == authoring.MYSTERY_EXISTS:
            return _object_add_page(
                role, form, {}, behavior_form,
                completion=_completion_view(role, submitted),
                page_error=str(error), volume=shown_volume,
            )
        return _object_add_page(
            role, form, {getattr(error, "field", "name"): [str(error)]}, behavior_form,
            completion=_completion_view(role, submitted), volume=shown_volume,
        )
    staging.collect_released(g.db, _assets_root())
    return redirect_with_toast(
        f"/story/objects/{object_id}", f"{form['name'].strip()} added to the story."
    )


def _draft_key(new: bool = False) -> str:
    value = request.args.get("draft") or request.form.get("draft")
    if value is None and new:
        return str(uuid4())
    try:
        if value is not None and str(UUID(value)) == value:
            return value
    except ValueError as error:
        note(error)
        pass
    abort(400, "Open a fresh editor to continue.")


def _add_content_base(role: str) -> str:
    return f"/story/objects/new/{role}/content"


def _add_content_form_key(role: str, purpose: str, kind: str, language_id: str) -> str:
    return f"object-add:{role}:{_draft_key()}:content:{purpose}:{kind}:{language_id}"


def _add_content_target(role: str, purpose: str, language_id: str) -> None:
    if role not in OBJECT_ROLES or purpose not in OBJECT_PURPOSES[role]:
        abort(404)
    language = g.db.execute(
        "SELECT id FROM language WHERE id=? AND story_id=? AND removed_ms IS NULL",
        (language_id, installation(g.db)["story_id"]),
    ).fetchone()
    if language is None:
        abort(404)


def _install_staged_transcript(
    object_id: str, staged_id: str, language_id: str, purpose: str
) -> None:
    row = g.db.execute("SELECT digest FROM staged_asset WHERE id=?", (staged_id,)).fetchone()
    if row is None:
        raise content.ContentError("That upload expired. Upload it again.")
    text = asset_path(_assets_root(), row["digest"]).read_text(encoding="utf-8")
    content.install_transcript(
        g.db,
        _generation_root(),
        object_id=object_id,
        language_id=language_id,
        purpose=purpose,
        text=text,
        actor_id=g.account["id"],
        now=staff_clock(),
    )


def _install_staged_content(object_id: str, role: str) -> None:
    for field, kind in (("staged_audio", "audio"), ("staged_transcript", "transcript")):
        slots: set[tuple[str, str]] = set()
        for value in request.form.getlist(field):
            parts = value.split("|")
            if len(parts) != 3:
                raise content.ContentError("An upload could not be selected.")
            staged_id, purpose, language_id = parts
            _add_content_target(role, purpose, language_id)
            row = _staged_row(role, kind, purpose, language_id)
            slot = (purpose, language_id)
            if row is None or row["id"] != staged_id or slot in slots:
                raise content.ContentError(
                    "An upload changed or expired. Choose the file again."
                )
            slots.add(slot)
            if kind == "audio":
                content.install_staged_audio(
                    g.db, _generation_root(), staged_id=staged_id, object_id=object_id,
                    language_id=language_id, purpose=purpose, actor_id=g.account["id"],
                    now=staff_clock(),
                )
            else:
                _install_staged_transcript(object_id, staged_id, language_id, purpose)
                staging.discard_staged(g.db, _assets_root(), staged_id)


def _staged_add_map(role: str, draft: str) -> dict[tuple[str, str, str], sqlite3.Row]:
    rows = g.db.execute(
        "SELECT * FROM staged_asset WHERE account_id=? AND form_key LIKE ?",
        (g.account["id"], f"object-add:{role}:{draft}:content:%"),
    ).fetchall()
    staged: dict[tuple[str, str, str], sqlite3.Row] = {}
    for row in rows:
        purpose, kind, language_id = row["form_key"].split(":")[4:]
        staged[(purpose, kind, language_id)] = row
    return staged


def _staged_row(role: str, kind: str, purpose: str, language_id: str) -> sqlite3.Row | None:
    row: sqlite3.Row | None = g.db.execute(
        "SELECT * FROM staged_asset WHERE account_id=? AND form_key=? AND expires_ms>?"
        " ORDER BY rowid DESC LIMIT 1",
        (g.account["id"], _add_content_form_key(role, purpose, kind, language_id),
         staff_clock().wall_ms),
    ).fetchone()
    return row


@objects_bp.post("/story/objects/new/<role>/content/audio")
def object_add_content_audio_upload(role: str) -> Response:
    purpose = request.form.get("purpose", "")
    language_id = request.form.get("language_id", "")
    _add_content_target(role, purpose, language_id)
    upload = request.files.get("audio")
    if upload is None or not upload.filename:
        return jsonify({"error": "Choose a recording file first."})
    form_key = _add_content_form_key(role, purpose, "audio", language_id)
    try:
        staged_id, duration = content.stage_audio(
            g.db, _generation_root(), source=upload.stream, name=upload.filename,
            purpose=purpose,
            account_id=g.account["id"], form_key=form_key, ttl_ms=AUDIO_STAGE_TTL_MS,
            now=staff_clock(),
        )
    except content.ContentError as error:
        note(error)
        return jsonify({"error": str(error)})
    staging.collect_released(g.db, _assets_root())
    return jsonify({
        "ok": True,
        "staged": staged_id,
        "name": upload.filename,
        "duration_ms": duration,
    })


@objects_bp.get("/story/objects/new/<role>/content/audio")
def object_add_content_audio_file(role: str) -> Response:
    purpose = request.args.get("purpose", "")
    language_id = request.args.get("language_id", "")
    _add_content_target(role, purpose, language_id)
    row = _staged_row(role, "audio", purpose, language_id)
    if row is None or row["id"] != request.args.get("staged"):
        abort(404)
    response = send_file(
        asset_path(_assets_root(), row["digest"]), mimetype=content.AUDIO_MEDIA,
    )
    response.headers["Cache-Control"] = "private, no-store"
    return response


@objects_bp.post("/story/objects/new/<role>/content/transcript")
def object_add_content_transcript_save(role: str) -> Response:
    purpose = request.form.get("purpose", "")
    language_id = request.form.get("language_id", "")
    _add_content_target(role, purpose, language_id)
    upload = request.files.get("transcript")
    if upload is not None and upload.filename:
        raw = upload.stream.read(content.TRANSCRIPT_SIZE_LIMIT + 1)
        if len(raw) > content.TRANSCRIPT_SIZE_LIMIT:
            return jsonify({"error": "That transcript is larger than 1 MB."})
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            note(error)
            return jsonify({
                "error": (
                    "That file is not UTF-8 text. Upload it as UTF-8, or type the text instead."
                ),
            })
    else:
        text = request.form.get("text", "")
    if not text.strip():
        return jsonify({"error": "Write the transcript before saving."})
    if len(text.encode("utf-8")) > content.TRANSCRIPT_SIZE_LIMIT:
        return jsonify({"error": "That transcript is larger than 1 MB."})
    form_key = _add_content_form_key(role, purpose, "transcript", language_id)
    staged_id = staging.stage_asset(
        g.db,
        _assets_root(),
        request=staging.StageRequest(
            account_id=g.account["id"],
            form_key=form_key,
            purpose="transcript",
            source=io.BytesIO(text.encode("utf-8")),
            name="transcript.txt",
            media_type=content.TEXT_MEDIA,
            limit=content.TRANSCRIPT_SIZE_LIMIT,
            ttl_ms=AUDIO_STAGE_TTL_MS,
            replace=True,
        ),
        now=staff_clock(),
    )
    return jsonify({"ok": True, "staged": staged_id, "name": "transcript.txt"})


@objects_bp.get("/story/objects/new/<role>/content/transcript")
def object_add_content_transcript_text(role: str) -> Response:
    purpose = request.args.get("purpose", "")
    language_id = request.args.get("language_id", "")
    _add_content_target(role, purpose, language_id)
    row = _staged_row(role, "transcript", purpose, language_id)
    if row is None or row["id"] != request.args.get("staged"):
        abort(404)
    text = asset_path(_assets_root(), row["digest"]).read_text(encoding="utf-8")
    response = jsonify({"text": text})
    response.headers["Cache-Control"] = "private, no-store"
    return response


@objects_bp.post("/story/objects/new/<role>/discard-draft")
def object_add_discard_draft(role: str) -> Response:
    if role not in OBJECT_ROLES:
        abort(404)
    draft = _draft_key()
    with mutation(g.db):
        for row in _staged_add_map(role, draft).values():
            staging.discard_staged(g.db, _assets_root(), row["id"])
        staging.discard_form(
            g.db, _assets_root(), g.account["id"], _picture_form_key(role, draft),
        )
    staging.collect_released(g.db, _assets_root())
    return jsonify({"ok": True})


@objects_bp.post("/story/objects/new/<role>/content/discard")
def object_add_content_discard(role: str) -> Response:
    purpose = request.form.get("purpose", "")
    language_id = request.form.get("language_id", "")
    _add_content_target(role, purpose, language_id)
    kind = request.form.get("kind", "")
    if kind not in ("audio", "transcript"):
        return jsonify({"error": "Choose what to remove first."})
    with mutation(g.db):
        row = _staged_row(role, kind, purpose, language_id)
        if row and row["id"] != request.form.get("staged"):
            return jsonify({"error": "This upload changed. Reload the form first."})
        if row:
            staging.discard_staged(g.db, _assets_root(), row["id"])
    staging.collect_released(g.db, _assets_root())
    return jsonify({"ok": True})


@objects_bp.get("/story/objects/<object_id>")
def object_detail_page(object_id: str) -> Response | str:
    return _object_detail_page(_object_record(object_id))


@objects_bp.post("/story/objects/<object_id>")
def object_detail(object_id: str) -> Response | str:
    record = _object_record(object_id)
    form = {key: request.form.get(key, "") for key in OBJECT_FIELDS}
    behavior_form = None if record["role"] == "mystery" else _behavior_form()
    errors: dict[str, list[str]] = {}
    page_error = None
    try:
        revision = int(request.form.get("revision", ""))
    except ValueError as error:
        note(error)
        abort(400)
    previous_picture = _picture_view(object_id)
    record_picture_description = previous_picture["description"] if previous_picture else None
    description = request.form.get("picture_description")
    description = description.strip() if description is not None else ""
    staged_row = _selected_picture(object_id)
    requires_description = staged_row is not None or (
        previous_picture is not None and "picture_description" in request.form
    )
    if requires_description and not description:
        errors["picture_description"] = [
            "Write an image description before using the picture."
        ]
        return _object_detail_page(
            record,
            form=form,
            errors=errors,
            page_error=page_error,
            behavior=behavior_form,
            node_id=request.form.get("node_id"),
        )
    completion = None
    volume = None
    submitted = None
    shown_volume = _mystery_volume(object_id, request.form.get("volume"))
    if record["role"] == "mystery":
        submitted = _completion_submitted()
        try:
            completion = authoring.checked_completion(
                g.db,
                request.form.get("completion_mode", ""),
                request.form.get("completion_count", ""),
                request.form.getlist("completion_whisper"),
            )
            volume = authoring.checked_volume(request.form.get("volume"))
        except authoring.CompletionError as error:
            note(error)
            if error.field == "completion_mode":
                page_error = str(error)
            else:
                errors[error.field] = [str(error)]
            return _object_detail_page(
                record,
                form=form,
                errors=errors,
                page_error=page_error,
                behavior=behavior_form,
                node_id=request.form.get("node_id"),
                completion=_completion_view(record["role"], submitted),
                volume=shown_volume,
            )
        except authoring.AuthoringError as error:
            note(error)
            errors["volume"] = [str(error)]
            return _object_detail_page(
                record,
                form=form,
                errors=errors,
                page_error=page_error,
                behavior=behavior_form,
                node_id=request.form.get("node_id"),
                completion=_completion_view(record["role"], submitted),
                volume=shown_volume,
            )
    try:
        with mutation(g.db):
            authoring.update_object(
                g.db,
                draft=authoring.ObjectDraft(
                    name=form["name"],
                    location=form["location"],
                    catalogue_number=form["catalogue_number"],
                    behavior_form=behavior_form,
                    node_id=request.form.get("node_id") if "node_id" in request.form else None,
                    completion=completion,
                    volume=volume,
                ),
                object_id=object_id,
                revision=revision,
                actor_id=g.account["id"],
                now=staff_clock(),
            )
            staged_row = _selected_picture(object_id)
            if staged_row is not None:
                _commit_picture(object_id, staged_row, description)
            elif description and description != record_picture_description:
                g.db.execute(
                    "UPDATE object_picture SET description=? WHERE object_id=?",
                    (description, object_id),
                )
                g.db.execute("UPDATE object SET revision=revision+1 WHERE id=?", (object_id,))
                _log_picture("picture_description_changed", object_id)
            cards_service.sync_reminder(g.db, staff_clock())
    except (authoring.AuthoringError, authoring.CompletionError) as error:
        note(error)
        message = str(error)
        if isinstance(error, (authoring.CompletionError, authoring.FieldError)):
            errors[error.field] = [message]
        elif message.startswith("Give this object"):
            errors["name"] = [message]
        else:
            page_error = message
        return _object_detail_page(
            record,
            form=form,
            errors=errors,
            page_error=page_error,
            behavior=behavior_form,
            node_id=request.form.get("node_id"),
            completion=_completion_view(record["role"], submitted),
            volume=shown_volume,
        )
    staging.collect_released(g.db, _assets_root())
    saved = f"Changes saved for {form['name'].strip()}."
    if request.form.get("then") == "test" and staff_tests.refusal(g.db, object_id) is None:
        test_id = staff_tests.request(g.db, object_id, g.account["id"], staff_clock())
        return redirect_with_toast(f"{request.path}?testing={test_id}", saved)
    return redirect_with_toast(request.path, saved)


@objects_bp.post("/story/objects/<object_id>/test")
def object_test(object_id: str) -> Response | tuple[Response, int]:
    _object_record(object_id)
    reason = staff_tests.refusal(g.db, object_id)
    if reason is not None:
        return jsonify({"error": reason}), 409
    test_id = staff_tests.request(g.db, object_id, g.account["id"], staff_clock())
    return jsonify({"request": test_id})


@objects_bp.post("/story/objects/<object_id>/reconnect")
def object_reconnect(object_id: str) -> Response:
    _object_record(object_id)
    test_id = staff_tests.request(
        g.db, object_id, g.account["id"], staff_clock(), intent="readiness",
    )
    return jsonify({"request": test_id})


@objects_bp.get("/story/objects/<object_id>/test-status")
def object_test_status(object_id: str) -> Response:
    record = _object_record(object_id)
    test_id = request.args.get("request", "")
    intent = staff_tests.intent_for(g.db, test_id, object_id, g.account["id"])
    if intent is None:
        abort(404)
    return jsonify(staff_tests.report(
        g.db, test_id, record["name"], record["role"], intent=intent, object_id=object_id,
    ))


def _picture_form_key(target: str, draft: str) -> str:
    return f"object:{target}:{draft}:picture"


def _picture_view(object_id: str) -> dict[str, object] | None:
    row = g.db.execute(
        "SELECT p.asset_digest, p.description, p.width_px, p.height_px,"
        " p.phone_digest, p.name, a.media_type, a.size_bytes FROM object_picture p"
        " JOIN asset a ON a.digest=p.asset_digest WHERE p.object_id=?",
        (object_id,),
    ).fetchone()
    if row is None:
        return None
    view = dict(row)
    view["size_mb"] = round(row["size_bytes"] / 1_000_000, 1)
    view["url"] = f"/assets/{row['asset_digest']}"
    return view


@objects_bp.get("/assets/<digest>")
def asset_file(digest: str) -> Response:
    if not staging.is_published_asset(g.db, digest):
        abort(404)
    row = g.db.execute("SELECT media_type FROM asset WHERE digest=?", (digest,)).fetchone()
    if row is None:
        abort(404)
    return send_file(asset_path(_assets_root(), digest), mimetype=row["media_type"])


def _converted_logo(digest: str, ink: str) -> Response:
    hub = installation(g.db)
    if digest != "echotrace" and digest != hub["logo_digest"]:
        abort(404)
    source = None
    reason = ""
    if digest != "echotrace" and hub["logo_digest"]:
        try:
            source = asset_path(_assets_root(), hub["logo_digest"])
            if not source.is_file():
                source = None
                reason = "missing"
        except (OSError, ValueError) as error:
            note(error)
            source = None
            reason = "missing"
    if source is None and digest != "echotrace":
        LOGGER.warning("staff logo fallback digest=%s reason=%s", digest, reason or "missing")
    try:
        if source is None:
            data, media = visitor_assets.converted_logo(
                visitor_assets.fallback_logo_path(), ink
            )
        else:
            data, media = visitor_assets.converted_logo(source, ink)
    except (OSError, ValueError) as error:
        note(error)
        if source is None:
            abort(404)
        LOGGER.warning("staff logo fallback digest=%s reason=%s", digest, error)
        data, media = visitor_assets.converted_logo(
            visitor_assets.fallback_logo_path(), ink
        )
    response = Response(data, mimetype=media)
    response.headers["Cache-Control"] = "private, no-store"
    return response


@objects_bp.get("/visitor-media/logo/<digest>")
def visitor_logo(digest: str) -> Response:
    return _converted_logo(digest, visitor_assets.OFF_WHITE)


@objects_bp.get("/visitor-media/print-logo/<digest>")
def visitor_print_logo(digest: str) -> Response:
    return _converted_logo(digest, visitor_assets.BLACK)


@objects_bp.get("/visitor-media/fonts/<filename>")
def visitor_font(filename: str) -> Response:
    found = visitor_assets.public_font_file(filename)
    if found is None:
        abort(404)
    path, media = found
    response = send_file(path, mimetype=media, conditional=True)
    response.headers["Cache-Control"] = "private, max-age=3600"
    return response


@objects_bp.get("/visitor-static/<filename>")
def visitor_static(filename: str) -> Response:
    from hub.visitor.routes import STATIC as VISITOR_STATIC
    from hub.visitor.routes import STATIC_FILES as VISITOR_STATIC_FILES
    media = VISITOR_STATIC_FILES.get(filename)
    path = VISITOR_STATIC / filename
    if media is None or not path.is_file():
        abort(404)
    return send_file(path, mimetype=media, conditional=True)


def _picture_base(target: str) -> str:
    path = f"new/{target}" if target in OBJECT_ROLES else target
    return f"/story/objects/{path}/picture"


def _check_picture_target(target: str) -> None:
    if target not in OBJECT_ROLES:
        _object_record(target)


def _picture_row(target: str, draft: str, selected: str) -> sqlite3.Row | None:
    row = g.db.execute(
        "SELECT * FROM staged_asset WHERE id=? AND form_key=? AND account_id=?"
        " AND purpose='picture' AND expires_ms>?",
        (selected, _picture_form_key(target, draft), g.account["id"], staff_clock().wall_ms),
    ).fetchone()
    return cast(sqlite3.Row | None, row)


def _selected_picture(target: str) -> sqlite3.Row | None:
    selected = request.form.get("staged_picture") or request.args.get("picture")
    if not selected:
        return None
    row = _picture_row(target, _draft_key(), selected)
    if row is None:
        abort(409, "This picture expired. Upload it again.")
    return row


def _stage_picture(target: str, picture: pictures.Picture) -> dict[str, object]:
    draft = _draft_key()
    with mutation(g.db):
        _check_picture_target(target)
        staged_id = staging.stage_asset(
            g.db,
            _assets_root(),
            request=staging.StageRequest(
                account_id=g.account["id"],
                form_key=_picture_form_key(target, draft),
                purpose="picture",
                source=io.BytesIO(picture.full),
                name=picture.name,
                media_type=picture.media,
                limit=pictures.PICTURE_SIZE_LIMIT,
                ttl_ms=PICTURE_STAGE_TTL_MS,
            ),
            now=staff_clock(),
        )
        digest = pictures.store_phone(g.db, _generation_root(), picture, staff_clock())
        g.db.execute(
            "UPDATE staged_asset SET phone_digest=?, width_px=?, height_px=? WHERE id=?",
            (digest, picture.width, picture.height, staged_id),
        )
    return {
        "staged": staged_id, "name": picture.name, "width": picture.width,
        "height": picture.height, "size": len(picture.full),
        "url": f"{_picture_base(target)}/staged?draft={draft}&picture={staged_id}",
    }


def _staged_picture_view(target: str, draft: str) -> dict[str, object] | None:
    selected = request.form.get("staged_picture") or request.args.get("picture")
    row = _picture_row(target, draft, selected) if selected else None
    if row is None:
        return None
    return {
        "id": row["id"], "name": row["name"] or "Unnamed picture",
        "media_type": row["media_type"], "size": row["size_bytes"],
        "url": f"{_picture_base(target)}/staged?draft={draft}&picture={row['id']}",
    }


def _log_picture(kind: str, object_id: str) -> None:
    log_activity(
        g.db, staff_clock().wall_ms, kind, {"object": object_id}, actor_id=g.account["id"],
    )


def _commit_picture(object_id: str, row: sqlite3.Row, description: str) -> None:
    pictures.attach_picture(
        g.db, _generation_root(), object_id, row["digest"], row["phone_digest"], description,
        row["width_px"], row["height_px"], row["name"],
    )
    g.db.execute("UPDATE object SET revision=revision+1 WHERE id=?", (object_id,))
    staging.discard_staged(g.db, _assets_root(), row["id"])
    _log_picture("picture_saved", object_id)


@objects_bp.get("/story/objects/new/<target>/picture/staged")
@objects_bp.get("/story/objects/<target>/picture/staged")
def object_picture_staged(target: str) -> Response:
    _check_picture_target(target)
    selected = request.args.get("picture", "")
    row = _picture_row(target, _draft_key(), selected) if selected else None
    if row is None:
        abort(404)
    response = send_file(
        asset_path(_assets_root(), row["digest"]), mimetype=row["media_type"]
    )
    response.headers["Cache-Control"] = "private, no-store"
    return response


@objects_bp.post("/story/objects/new/<target>/picture")
@objects_bp.post("/story/objects/<target>/picture")
def object_picture_upload(target: str) -> Response:
    _check_picture_target(target)
    upload = request.files.get("picture")
    if upload is None or not upload.filename:
        return jsonify({"error": "Choose a picture file first."})
    try:
        picture = pictures.inspect_picture(upload.stream, upload.filename)
    except pictures.PictureError as error:
        note(error)
        return jsonify({"error": str(error)})
    return jsonify(_stage_picture(target, picture))


@objects_bp.post("/story/objects/new/<target>/picture/url")
@objects_bp.post("/story/objects/<target>/picture/url")
def object_picture_from_url(target: str) -> Response:
    _check_picture_target(target)
    try:
        data, name = pictures.open_picture_url(
            request.form.get("url", "").strip(), _import_hosts()
        )
        picture = pictures.inspect_picture(io.BytesIO(data), name)
    except (pictures.PictureError, ValueError) as error:
        note(error)
        return jsonify({"error": str(error) if isinstance(error, pictures.PictureError)
                        else pictures.ADDRESS_ERROR})
    return jsonify(_stage_picture(target, picture))


@objects_bp.post("/story/objects/new/<target>/picture/discard")
@objects_bp.post("/story/objects/<target>/picture/discard")
def object_picture_discard(target: str) -> Response:
    _check_picture_target(target)
    selected = request.form.get("staged_picture")
    if selected:
        row = _picture_row(target, _draft_key(), selected)
        if row:
            staging.discard_staged(g.db, _assets_root(), row["id"])
    return jsonify({"ok": True})


@objects_bp.post("/story/objects/<object_id>/picture/remove")
def object_picture_remove(object_id: str) -> Response:
    with mutation(g.db):
        record = _object_record(object_id)
        if str(record["revision"]) != request.form.get("revision"):
            return redirect_with_toast(
                f"/story/objects/{object_id}",
                "This object changed after you opened it. Review the picture again.", "error",
            )
        if _picture_view(object_id) is not None:
            _log_picture("picture_removed", object_id)
        pictures.remove_picture(g.db, _generation_root(), object_id)
        g.db.execute("UPDATE object SET revision=revision+1 WHERE id=?", (object_id,))
    staging.collect_released(g.db, _assets_root())
    return redirect_with_toast(
        f"/story/objects/{object_id}", "Picture removed from this object."
    )


@objects_bp.post("/story/objects/<object_id>/remove")
def object_remove(object_id: str) -> Response:
    record = _object_record(object_id)
    node = g.db.execute(
        "SELECT node_id FROM object_node WHERE object_id=?", (object_id,)
    ).fetchone()
    try:
        authoring.remove_object(
            g.db,
            assets=_assets_root(),
            object_id=object_id,
            confirmed_required=frozenset(request.form.getlist("remaining_required")),
            actor_id=g.account["id"],
            now=staff_clock(),
        )
    except authoring.AuthoringError as error:
        note(error)
        return redirect_with_toast(
            f"/story/objects/{object_id}", str(error), "error"
        )
    cards_service.sync_reminder(g.db, staff_clock())
    free = f" {node['node_id']} is free." if node is not None else ""
    return redirect_with_toast(
        "/story", f"{record['name']} is removed from the story.{free}"
    )


def _content_target(object_id: str, purpose: str, language_id: str) -> sqlite3.Row:
    record = _object_record(object_id)
    if purpose not in OBJECT_PURPOSES[record["role"]]:
        abort(404)
    language = g.db.execute(
        "SELECT id FROM language WHERE id=? AND story_id=? AND removed_ms IS NULL",
        (language_id, installation(g.db)["story_id"]),
    ).fetchone()
    if language is None:
        abort(404)
    return record


def _current_content(object_id: str, purpose: str, language_id: str) -> sqlite3.Row | None:
    row: sqlite3.Row | None = g.db.execute(
        "SELECT id, audio_digest, transcript_digest FROM content_revision"
        " WHERE object_id=? AND language_id=? AND purpose=? AND current=1",
        (object_id, language_id, purpose),
    ).fetchone()
    return row


def _check_content_version(object_id: str, purpose: str, language_id: str) -> None:
    row = _current_content(object_id, purpose, language_id)
    version = row["id"] if row else ""
    if request.form.get("content_version", "") != version:
        raise content.ContentError(
            "This recording or transcript changed. Reload the record to continue."
        )


@objects_bp.post("/story/objects/<object_id>/content/audio")
def object_content_audio_upload(object_id: str) -> Response:
    purpose = request.form.get("purpose", "")
    language_id = request.form.get("language_id", "")
    _content_target(object_id, purpose, language_id)
    upload = request.files.get("audio")
    if upload is None or not upload.filename:
        return jsonify({"error": "Choose a recording file first."})
    try:
        staged_id, duration = content.stage_audio(
            g.db, _generation_root(), source=upload.stream, name=upload.filename,
            purpose=purpose,
            account_id=g.account["id"], form_key=f"object:{object_id}:content",
            ttl_ms=AUDIO_STAGE_TTL_MS, now=staff_clock(),
        )
        try:
            with mutation(g.db):
                _content_target(object_id, purpose, language_id)
                _check_content_version(object_id, purpose, language_id)
                content.install_staged_audio(
                    g.db, _generation_root(), staged_id=staged_id, object_id=object_id,
                    language_id=language_id, purpose=purpose, actor_id=g.account["id"],
                    now=staff_clock(),
                )
        finally:
            staging.discard_staged(g.db, _assets_root(), staged_id)
    except content.ContentError as error:
        note(error)
        return jsonify({"error": str(error)})
    row = _current_content(object_id, purpose, language_id)
    return jsonify({"ok": True, "name": upload.filename, "duration_ms": duration,
                    "version": row["id"] if row else ""})


@objects_bp.get("/story/objects/<object_id>/content/audio")
def object_content_audio_file(object_id: str) -> Response:
    purpose = request.args.get("purpose", "")
    language_id = request.args.get("language_id", "")
    _content_target(object_id, purpose, language_id)
    row = _current_content(object_id, purpose, language_id)
    if row is None or row["audio_digest"] is None:
        abort(404)
    return send_file(
        asset_path(_assets_root(), row["audio_digest"]), mimetype=content.AUDIO_MEDIA
    )


@objects_bp.post("/story/objects/<object_id>/content/transcript")
def object_content_transcript_save(object_id: str) -> Response:
    purpose = request.form.get("purpose", "")
    language_id = request.form.get("language_id", "")
    _content_target(object_id, purpose, language_id)
    upload = request.files.get("transcript")
    if upload is not None and upload.filename:
        raw = upload.stream.read(content.TRANSCRIPT_SIZE_LIMIT + 1)
        if len(raw) > content.TRANSCRIPT_SIZE_LIMIT:
            return jsonify({"error": "That transcript is larger than 1 MB."})
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            note(error)
            return jsonify({
                "error": (
                    "That file is not UTF-8 text. Upload it as UTF-8, or type the text instead."
                ),
            })
    else:
        text = request.form.get("text", "")
    if not text.strip():
        return jsonify({"error": "Write the transcript before saving."})
    try:
        with mutation(g.db):
            _content_target(object_id, purpose, language_id)
            _check_content_version(object_id, purpose, language_id)
            content.install_transcript(
                g.db,
                _generation_root(),
                object_id=object_id,
                language_id=language_id,
                purpose=purpose,
                text=text,
                actor_id=g.account["id"],
                now=staff_clock(),
            )
    except content.ContentError as error:
        note(error)
        return jsonify({"error": str(error)})
    staging.collect_released(g.db, _assets_root())
    row = _current_content(object_id, purpose, language_id)
    return jsonify({"ok": True, "version": row["id"] if row else ""})


@objects_bp.get("/story/objects/<object_id>/content/transcript")
def object_content_transcript_text(object_id: str) -> Response:
    purpose = request.args.get("purpose", "")
    language_id = request.args.get("language_id", "")
    _content_target(object_id, purpose, language_id)
    row = _current_content(object_id, purpose, language_id)
    if row is None or row["transcript_digest"] is None:
        abort(404)
    text = asset_path(_assets_root(), row["transcript_digest"]).read_text(encoding="utf-8")
    return jsonify({"text": text})


@objects_bp.post("/story/objects/<object_id>/content/remove")
def object_content_remove(object_id: str) -> Response:
    purpose = request.form.get("purpose", "")
    language_id = request.form.get("language_id", "")
    _content_target(object_id, purpose, language_id)
    kind = request.form.get("kind", "")
    if kind not in ("audio", "transcript"):
        return jsonify({"error": "Choose what to remove first."})
    try:
        with mutation(g.db):
            _content_target(object_id, purpose, language_id)
            _check_content_version(object_id, purpose, language_id)
            content.remove_content(
                g.db,
                _assets_root(),
                object_id=object_id,
                language_id=language_id,
                purpose=purpose,
                kind=kind,
                actor_id=g.account["id"],
                now=staff_clock(),
            )
    except content.ContentError as error:
        note(error)
        return jsonify({"error": str(error)})
    staging.collect_released(g.db, _assets_root())
    row = _current_content(object_id, purpose, language_id)
    return jsonify({"ok": True, "version": row["id"] if row else ""})


def _object_detail_page(
    record: sqlite3.Row,
    form: dict[str, str] | None = None,
    errors: dict[str, list[str]] | None = None,
    page_error: str | None = None,
    behavior: dict[str, str] | None = None,
    node_id: str | None = None,
    completion: dict[str, object] | None = None,
    volume: str | None = None,
) -> str:
    form = form or {key: record[key] or "" for key in OBJECT_FIELDS}
    if request.method == "POST":
        form["picture_description"] = request.form.get("picture_description", "")
    draft = _draft_key(new=True)
    now = staff_clock()
    hub = installation(g.db)
    context = Context(
        now.wall_ms, hub["timezone"], _storage_percent(_generation_root())
    )
    issue_rows = [
        describe(g.db, issue, context)
        for issue in open_issues(g.db)
        if issue.level != "reminder" and issue.object_id == record["id"]
    ]
    node_current = node_id
    if node_current is None:
        node_current = (
            g.db.execute(
                "SELECT node_id FROM object_node WHERE object_id=?", (record["id"],)
            ).fetchone()
            or [""]
        )[0]
    defaults = g.db.execute("SELECT * FROM object_defaults WHERE id=1").fetchone()
    meta = _behavior_defaults(defaults)
    behavior_values = behavior or _behavior_form_values(g.db, record["id"])
    story_id = hub["story_id"]
    main = g.db.execute(
        "SELECT l.id, l.name"
        " FROM story s JOIN language l ON l.id=s.main_language_id AND l.published=1"
        " WHERE s.id=?",
        (story_id,),
    ).fetchone()
    picture = _picture_view(record["id"])
    if picture:
        picture["preview_url"] = f"/assets/{picture['phone_digest'] or picture['asset_digest']}"
    preview = {"name": main["name"] if main else ""}
    main_id = main["id"] if main else None
    if record["role"] == "mystery":
        visitor_phone = visitor_pages.preview_mystery(
            g.db, _assets_root(), record["public_id"], language_id=main_id
        )
    else:
        visitor_phone = visitor_pages.preview_transcript(
            g.db, _assets_root(), record["public_id"], language_id=main_id
        )
    test_refusal = staff_tests.refusal(g.db, record["id"])
    testing_id = request.args.get("testing", "")
    testing = (
        testing_id
        if staff_tests.intent_for(g.db, testing_id, record["id"], g.account["id"]) == "audible"
        and staff_tests.state(g.db, testing_id) == "testing"
        else None
    )
    return render_template(
        "staff/object_detail.html",
        active="story",
        role=record["role"],
        exhibit_open=bool(hub["is_open"]),
        page=OBJECT_PAGE[record["role"]],
        tabs=[(section[0], section[2]) for section in OBJECT_PAGE[record["role"]]["sections"]],
        record=record,
        form=form,
        errors=errors or {},
        page_error=page_error,
        issue_rows=issue_rows,
        remaining_required=authoring.remaining_required(g.db, record["id"]),
        behavior=behavior_values,
        behavior_defaults=meta,
        behavior_status=_behavior_status(behavior_values, meta),
        nodes=_node_options(g.db, record["id"], record["role"]),
        node_current=node_current or "",
        tables={
            purpose: content.language_rows(g.db, story_id, purpose, record["id"])
            for purpose in OBJECT_PURPOSES[record["role"]]
        },
        preview=preview,
        visitor_phone=visitor_phone,
        picture=picture,
        staged=_staged_picture_view(record["id"], draft),
        draft=draft, picture_base=_picture_base(record["id"]),
        completion=completion
        if completion is not None
        else _completion_view(record["role"]),
        volume=volume if volume is not None else _mystery_volume(record["id"], None),
        defaults=defaults,
        test_refusal=test_refusal,
        testing=testing,
    )
