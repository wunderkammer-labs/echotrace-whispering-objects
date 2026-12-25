import sqlite3
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from uuid import uuid4

from flask import (
    Blueprint,
    abort,
    current_app,
    g,
    jsonify,
    render_template,
    request,
    send_file,
    url_for,
)
from werkzeug import Response

from hub.dashboard.common import redirect_with_toast, staff_clock
from hub.dashboard.web_records import note
from hub.services import exhibit, retirement, staff_tests
from hub.services import languages as languages_service
from hub.services import story as story_service
from hub.services.activity import log_activity
from hub.services.assets import asset_path
from hub.services.retirement_jobs import Request, RetirementJobs
from hub.services.time import local_moment
from hub.services.visits import installation

story_bp = Blueprint("story", __name__, template_folder="templates")


def _day(wall_ms: int, timezone: str) -> str:
    local = local_moment(wall_ms, timezone)
    return f"{local.strftime('%B')} {local.day}, {local.year}"


def _go(location: str) -> Response:
    return Response(status=302, headers={"Location": location})


@story_bp.get("/story")
def story_page() -> str:
    story = story_service.current(g.db)
    if story is None:
        return render_template(
            "staff/story_first_name.html",
            active="story",
            error="",
            name="",
            operation=str(uuid4()),
        )
    return _overview(story)


@story_bp.post("/story")
def create_story() -> Response | str:
    name = request.form.get("name", "")
    try:
        story_service.create(
            g.db,
            name=name,
            operation=request.form.get("operation", ""),
            actor_id=g.account["id"],
            now=staff_clock(),
        )
    except story_service.StoryError as error:
        note(error)
        if str(error) != story_service.NAME_BLANK:
            return redirect_with_toast("/story", str(error), "error")
        return render_template(
            "staff/story_first_name.html",
            active="story",
            error=story_service.NAME_BLANK,
            name=name,
            operation=str(uuid4()),
        )
    return _go("/story")


@story_bp.post("/story/rename")
def rename_story() -> Response | str:
    story = story_service.require(g.db)
    name = request.form.get("name", "")
    try:
        story_service.rename(
            g.db,
            name=name,
            operation=request.form.get("operation", ""),
            actor_id=g.account["id"],
            now=staff_clock(),
            expected=_submitted_story(),
        )
    except story_service.StoryError as error:
        note(error)
        if str(error) != story_service.NAME_BLANK:
            return redirect_with_toast("/story", str(error), "error")
        return _overview(story, rename_error=str(error), rename_open=True)
    return redirect_with_toast(
        "/story", f"The story is now called {name.strip()}. Print new cards in Visitor Cards."
    )


@story_bp.get("/story/languages")
def languages_page() -> Response:
    return _go("/story#languages")


@story_bp.get("/story/languages/picker")
def language_picker() -> Response:
    story = story_service.current(g.db)
    if story is None:
        return jsonify([])
    return jsonify(
        languages_service.picker(g.db, str(story["id"]), request.args.get("q", ""))
    )


@story_bp.post("/story/languages/add")
def add_language() -> Response:
    story = story_service.require(g.db)
    try:
        language_id = languages_service.add(
            g.db,
            story_id=str(story["id"]),
            tag=request.form.get("tag", ""),
            name=request.form.get("name", ""),
            direction=request.form.get("direction", "ltr"),
            operation=request.form.get("operation", ""),
            actor_id=g.account["id"],
            now=staff_clock(),
        )
    except languages_service.LanguageError as error:
        note(error)
        return redirect_with_toast("/story#languages", str(error), "error")
    name = g.db.execute("SELECT name FROM language WHERE id=?", (language_id,)).fetchone()["name"]
    return redirect_with_toast("/story#languages", f"{name} added as a draft.")


@story_bp.post("/story/languages/<language_id>/publish")
def publish_language(language_id: str) -> Response:
    story = story_service.require(g.db)
    try:
        languages_service.publish(
            g.db,
            story_id=str(story["id"]),
            language_id=language_id,
            operation=request.form.get("operation", ""),
            actor_id=g.account["id"],
            now=staff_clock(),
        )
    except languages_service.LanguageError as error:
        note(error)
        return redirect_with_toast("/story#languages", str(error), "error")
    name = g.db.execute("SELECT name FROM language WHERE id=?", (language_id,)).fetchone()["name"]
    return redirect_with_toast(
        "/story#languages", f"{name} is published. Visitors can choose it at check-out."
    )


@story_bp.post("/story/languages/<language_id>/unpublish")
def unpublish_language(language_id: str) -> Response:
    story = story_service.require(g.db)
    try:
        name = languages_service.name_of(g.db, str(story["id"]), language_id)
        tokens = languages_service.unpublish(
            g.db,
            story_id=str(story["id"]),
            language_id=language_id,
            operation=request.form.get("operation", ""),
            actor_id=g.account["id"],
            now=staff_clock(),
        )
    except languages_service.LanguageError as error:
        note(error)
        return redirect_with_toast("/story#languages", str(error), "error")
    message = f"{name} is unpublished."
    if tokens:
        main = story_service.require(g.db)["main_language_id"]
        fallback = languages_service.name_of(g.db, str(story["id"]), main)
        message += f" {tokens} tokens switched to {fallback}."
    return redirect_with_toast("/story#languages", message)


@story_bp.post("/story/objects/<object_id>/test-start")
def test_start(object_id: str) -> Response | str:
    reason = staff_tests.refusal(g.db, object_id)
    if reason is not None:
        return redirect_with_toast("/story", reason, "error")
    test_id = staff_tests.request(g.db, object_id, g.account["id"], staff_clock())
    return _go(f"/story/objects/{object_id}?testing={test_id}")


@story_bp.post("/story/order")
def save_order() -> Response:
    try:
        story_service.save_order(
            g.db,
            object_ids=request.form.getlist("ids"),
            operation=request.form.get("operation", ""),
            actor_id=g.account["id"],
            now=staff_clock(),
            expected=_submitted_story(),
        )
    except story_service.StoryError as error:
        note(error)
        return redirect_with_toast("/story", str(error), "error")
    return redirect_with_toast("/story", "Story order saved.")


def _submitted_story() -> tuple[str, int | None]:
    return request.form.get("story", ""), request.form.get("revision", type=int)


@story_bp.post("/story/languages/<language_id>/make-main")
def make_main_language(language_id: str) -> Response:
    story = story_service.require(g.db)
    try:
        languages_service.make_main(
            g.db,
            story_id=str(story["id"]),
            language_id=language_id,
            operation=request.form.get("operation", ""),
            actor_id=g.account["id"],
            now=staff_clock(),
        )
    except languages_service.LanguageError as error:
        note(error)
        return redirect_with_toast("/story#languages", str(error), "error")
    name = g.db.execute("SELECT name FROM language WHERE id=?", (language_id,)).fetchone()["name"]
    return redirect_with_toast("/story#languages", f"{name} is now the main language.")


@story_bp.post("/story/languages/<language_id>/remove")
def remove_language(language_id: str) -> Response:
    story = story_service.require(g.db)
    try:
        name = languages_service.remove(
            g.db,
            story_id=str(story["id"]),
            language_id=language_id,
            assets=Path(g.generation_root) / "assets",
            operation=request.form.get("operation", ""),
            actor_id=g.account["id"],
            now=staff_clock(),
        )
    except languages_service.LanguageError as error:
        note(error)
        return redirect_with_toast("/story#languages", str(error), "error")
    return redirect_with_toast("/story#languages", f"{name} is removed, with its files.")


def _overview(
    story: sqlite3.Row, rename_error: str = "", rename_open: bool = False
) -> str:
    db = g.db
    story_id = str(story["id"])
    states = story_service.object_states(db, story_id)
    gaps = exhibit.gaps(db, story_id)
    timezone = installation(db)["timezone"]
    languages = []
    for language in languages_service.rows(db, story_id):
        language_id = str(language["id"])
        missing = gaps.get(language_id, [])
        entry = {
            "id": language_id,
            "chip": str(language["tag"]).upper() if language["tag"] else str(language["name"]),
            "name": str(language["name"]),
            "published": bool(language["published"]),
            "main": bool(language["main"]),
            "missing": languages_service.missing_text(language, missing, len(states)),
            "gaps": missing,
            "publishable": bool(states) and not missing,
            "listen": languages_service.listen(db, story_id, language_id),
        }
        if language["main"]:
            entry["menu"] = "main"
        elif language["published"]:
            entry["menu"] = "published"
            summary = languages_service.unpublish_summary(db, story_id, language_id)
            entry["unpublish"] = summary
            entry["unpublish_body"] = (
                f"Visitors stop hearing {summary['name']}, and it is no longer offered"
                " at check-out."
            ) + (
                f" The {summary['tokens']} tokens out in {summary['name']} switch to"
                f" {summary['fallback']} for the rest of their visit."
                if summary["tokens"]
                else ""
            ) + (" Print new cards in Visitor Cards." if summary["used_on_cards"] else "")
        else:
            entry["menu"] = "draft"
            removed = languages_service.remove_summary(db, story_id, language_id)
            entry["remove"] = removed
            entry["remove_body"] = (
                f"The {removed['name']} draft and its files will be removed:"
                f" {removed['recordings']} recording"
                f"{'s' if removed['recordings'] != 1 else ''} and"
                f" {removed['transcripts']} transcript{'s' if removed['transcripts'] != 1 else ''}."
                + (" Past journeys keep their language." if removed["was_used"]
                   else " Visitors have never heard it.")
                + " This cannot be undone."
            )
        languages.append(entry)
    objects = []
    for obj in states.values():
        objects.append(
            {
                "id": obj.id,
                "name": obj.name,
                "location": obj.location,
                "role": obj.role,
                "status": obj.status,
                "fault_label": obj.fault_label,
                "test_refusal": staff_tests.refusal(db, obj.id),
                "attention": obj.attention,
                "missing_file": obj.missing_file,
                "missing_languages": [
                    language["id"]
                    for language in languages
                    if any(row["object_id"] == obj.id for row in gaps.get(str(language["id"]), []))
                ],
            }
        )
    earlier = [
        {
            "id": row["id"],
            "name": row["name"],
            "dates": _earlier_dates(row, timezone),
            "pdf_filename": _archive_filename(row, timezone, "pdf"),
            "csv_filename": _archive_filename(row, timezone, "csv"),
        }
        for row in db.execute(
            "SELECT id,name,live_since_ms,retired_ms FROM earlier_story ORDER BY retired_ms DESC"
        ).fetchall()
    ]
    main_name = next((row["name"] for row in languages if row["main"]), "")
    mystery_id = next((obj.id for obj in states.values() if obj.role == "mystery"), None)
    common_options = [
        {
            "value": entry["tag"],
            "label": entry["label"],
            "find": f"{entry['label']} {entry['tag']}",
            "disabled": entry["added"],
            "detail": "Added" if entry["added"] else None,
        }
        for entry in languages_service.picker(db, story_id, "", common_only=True)
    ]
    return render_template(
        "staff/story.html",
        active="story",
        story=story,
        live_since=_day(story["live_since_ms"], timezone)
        if story["live_since_ms"] is not None
        else "Not yet",
        objects=objects,
        languages=languages,
        earlier=earlier,
        mystery_exists=any(obj["role"] == "mystery" for obj in objects),
        open=bool(g.state["open"]),
        administrator=g.account["role"] == "administrator",
        rename_error=rename_error,
        rename_open=rename_open,
        rename_operation=str(uuid4()),
        order_operation=str(uuid4()),
        main_name=main_name,
        mystery_id=mystery_id,
        common_options=common_options,
        language_operation=str(uuid4()),
    )


def _start_new_refusal() -> str:
    if g.account["role"] != "administrator":
        return "Only administrators can start a new story."
    if g.state["open"]:
        return retirement.EXHIBIT_OPEN
    return ""


def _file_stem(name: str) -> str:
    kept = "".join(c if c.isalnum() or c in "-_ " else "" for c in name)
    return "-".join(kept.split()) or "story"


def _archive_filename(row: sqlite3.Row, timezone: str, kind: str) -> str:
    day = local_moment(int(row["retired_ms"]), timezone)
    suffix = "report" if kind == "pdf" else "data"
    extension = "pdf" if kind == "pdf" else "zip"
    return f"{_file_stem(str(row['name']))}-{suffix}-{day:%Y-%m-%d}.{extension}"


@story_bp.get("/story/start-new")
def start_new_page() -> Response | str:
    story = story_service.current(g.db)
    if story is None:
        return _go("/story")
    refusal = _start_new_refusal()
    if refusal:
        return redirect_with_toast("/story", refusal, "error")
    return _start_new_form(story)


def _start_new_form(
    story: sqlite3.Row, name: str = "", error: str = "", footer_error: str = "",
    status_url: str = "",
) -> str:
    return render_template(
        "staff/start_new_story.html",
        active="story",
        story_id=story["id"],
        story_revision=story["revision"],
        story_name=story["name"],
        error=error,
        footer_error=footer_error,
        name=name,
        operation=str(uuid4()),
        status_url=status_url,
    )


@story_bp.post("/story/start-new")
def start_new_submit() -> Response | str:
    story = story_service.current(g.db)
    if story is None:
        return _go("/story")
    refusal = _start_new_refusal()
    if refusal:
        return redirect_with_toast("/story", refusal, "error")
    name = request.form.get("name", "")
    if not name.strip():
        return _start_new_form(story, name, error="Give the new story a name.")
    jobs: RetirementJobs = current_app.extensions["retirement_jobs"]
    confirmation = Request(
        db_path=g.generation_root / "hub.db",
        story_id=request.form.get("story", ""),
        story_revision=request.form.get("revision", type=int),
        name=name,
        operation=request.form.get("operation", ""),
        actor_id=g.account["id"],
    )
    try:
        jobs.start(confirmation, staff_clock())
    except retirement.RetirementError as error:
        note(error)
        return _start_new_form(story, name, footer_error=str(error))
    return _go(url_for("story.retirement_status", operation=confirmation.operation))


@story_bp.get("/story/start-new/status/<operation>")
def retirement_status(operation: str) -> Response | str:
    if g.account["role"] != "administrator":
        abort(403)
    jobs: RetirementJobs = current_app.extensions["retirement_jobs"]
    job = jobs.lookup(operation, g.account["id"])
    if request.accept_mimetypes.best == "application/json":
        response = jsonify(pending=job is not None and job.pending)
        response.cache_control.no_store = True
        return response
    story = story_service.require(g.db)
    if job is None:
        archived = retirement.completed_archive(g.db, operation, g.account["id"])
        if not archived:
            return _start_new_form(story, footer_error=retirement.REPORT_FAILED)
        return _retirement_toast(archived)
    if job.pending:
        return _start_new_form(story, job.request.name, status_url=request.path)
    if job.error in (retirement.EXHIBIT_OPEN, retirement.STORY_CHANGED):
        return redirect_with_toast("/story", job.error, "error")
    if job.error:
        return _start_new_form(story, job.request.name, footer_error=job.error)
    return _retirement_toast(job.retired_name)


def _earlier_dates(row: Mapping[str, Any], timezone: str) -> str:
    if row["live_since_ms"] is None:
        return "Never opened"
    first, last = _day(row["live_since_ms"], timezone), _day(row["retired_ms"], timezone)
    return first if first == last else f"{first} to {last}"


def _retirement_toast(retired_name: str) -> Response:
    return redirect_with_toast(
        "/story",
        f"{retired_name} is retired. Its final report and data are under Earlier stories.",
    )


def _earlier_download(earlier_id: str, kind: str) -> Response:
    row = g.db.execute("SELECT * FROM earlier_story WHERE id=?", (earlier_id,)).fetchone()
    if row is None:
        abort(404)
    digest = str(row["pdf_digest"] if kind == "pdf" else row["csv_digest"])
    try:
        path = asset_path(g.generation_root / "assets", digest)
    except ValueError as error:
        note(error)
        abort(404)
    timezone = installation(g.db)["timezone"]
    media = "application/pdf" if kind == "pdf" else "application/zip"
    log_activity(
        g.db,
        staff_clock().wall_ms,
        "story_report_downloaded",
        {"story": earlier_id, "kind": kind},
        actor_id=g.account["id"],
    )
    return send_file(
        path,
        download_name=_archive_filename(row, timezone, kind),
        mimetype=media,
        as_attachment=True,
    )


@story_bp.get("/story/earlier/<earlier_id>/pdf")
def earlier_pdf(earlier_id: str) -> Response:
    return _earlier_download(earlier_id, "pdf")


@story_bp.get("/story/earlier/<earlier_id>/csv")
def earlier_csv(earlier_id: str) -> Response:
    return _earlier_download(earlier_id, "csv")
