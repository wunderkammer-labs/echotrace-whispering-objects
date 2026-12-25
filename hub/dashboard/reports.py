import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

from flask import Blueprint, Response, abort, g, jsonify, render_template, request, send_file
from werkzeug.datastructures import MultiDict

from hub import export_job
from hub.dashboard.web_records import note
from hub.db.store import mutation
from hub.services import report_downloads
from hub.services import report_view as view
from hub.services.activity import log_activity
from hub.services.issue_rows import SEVERITY, clock
from hub.services.reports import Projection, issue_wording, issues_in_range
from hub.services.routine_checks import staff_moment
from hub.services.visits import installation

reports_bp = Blueprint("reports", __name__)
PRESET_LABELS = (
    ("today", "Today"), ("last-3", "Last 3 days"), ("last-7", "Last 7 days"),
    ("last-30", "Last 30 days"), ("whole", "Whole exhibit"),
)
OBJECT_CHIPS = {
    "all": "All", "overlooked": "Overlooked", "wait": "Often a wait", "problems": "Had problems",
}
JOURNEY_CHIPS = {"all": "All", **view.RESULTS}
OBJECT_COLUMNS = (
    ("name", "Object"), ("heard", "Heard by"), ("stopped", "Stopped to listen"),
    ("through", "Listened through"), ("next", "Usually heard next"),
    ("missing", "Missing when prompted"), ("last", "Last heard, did not finish"),
)
ISSUE_COLUMNS = (
    ("raised_ms", "Raised"), ("level", "Level"), ("subject_label", "Object or token"),
    ("wording", "What happened"), ("resolved_ms", "Resolved"),
)
PAGE_SIZE = 10


@contextmanager
def read_snapshot(db: sqlite3.Connection) -> Iterator[None]:
    db.execute("SAVEPOINT reports_read")
    try:
        yield
    finally:
        db.execute("RELEASE reports_read")


def _active_story() -> sqlite3.Row | None:
    row: sqlite3.Row | None = g.db.execute(
        "SELECT s.* FROM installation i JOIN story s ON s.id=i.story_id WHERE i.id=1"
    ).fetchone()
    return row


def _window(story: sqlite3.Row, params: MultiDict[str, str]) -> view.ReportRange:
    name = params.get("range", "last-7")
    zone = installation(g.db)["timezone"]
    live = story["live_since_ms"]
    now = g.staff_wall_ms
    dates = params.get("from", ""), params.get("to", "")
    window = view.report_range(name, *dates, live, now, zone)
    if name != "custom" and params.get("fixed") == "1":
        fixed = view.report_range("custom", *dates, live, now, zone)
        start = fixed.start_ms
        if name == "whole" and live is not None:
            start = max(start, live)
        return replace(fixed, name=name, start_ms=start)
    return window


def _selected(params: MultiDict[str, str], key: str, available: dict[str, str]) -> tuple[str, ...]:
    requested = set(params.getlist(key))
    chosen = tuple(key for key in available if key in requested)
    if requested and not chosen:
        raise ValueError("Choose a language that has had journeys.")
    return chosen


def _language_line(ids: tuple[str, ...], available: dict[str, str]) -> str:
    if not ids or len(ids) == len(available):
        return "all languages"
    names = [available[lang] for lang in ids]
    if len(names) > 2:
        return f"{len(names)} of {len(available)} languages"
    if len(names) == 1:
        return f"{names[0]} only"
    return f"{', '.join(names[:-1])} and {names[-1]}"


def _page(rows: list[dict[str, Any]], requested: int) -> dict[str, Any]:
    page = min(max(requested, 1), max(1, (len(rows) + PAGE_SIZE - 1) // PAGE_SIZE))
    start = (page - 1) * PAGE_SIZE
    return {
        "page": page, "rows": rows[start:start + PAGE_SIZE], "start": start + bool(rows),
        "end": min(start + PAGE_SIZE, len(rows)), "total": len(rows),
    }


def objects_table(projection: Projection, params: MultiDict[str, str]) -> dict[str, Any]:
    rows, matches, counts, find, chip, order, reverse = view.filtered_objects(
        projection, params.get("object-find", "")[:256], params.get("object-chip", "all"),
        params.get("object-sort", ""), params.get("object-direction") == "desc",
    )
    return {
        **_page(matches, params.get("object-page", 1, type=int) or 1),
        "counts": counts if matches else dict.fromkeys(counts, 0),
        "all": len(rows), "find": find, "chip": chip, "order": order, "reverse": reverse,
        "columns": OBJECT_COLUMNS, "chips": OBJECT_CHIPS,
    }


def journeys_table(projection: Projection, params: MultiDict[str, str]) -> dict[str, Any]:
    rows = sorted(
        projection.journeys,
        key=lambda row: (row["result"] == "in_progress", row["checkout_ms"], row["id"]),
        reverse=True,
    )
    chip = params.get("journey-chip", "all")
    if chip not in JOURNEY_CHIPS:
        chip = "all"
    matching = [row for row in rows if chip == "all" or row["result"] == chip]
    page = _page(matching, params.get("journey-page", 1, type=int) or 1)
    now = staff_moment(g.db)
    page["rows"] = [view.journey_summary(projection, row, now) for row in page["rows"]]
    return {
        **page,
        "counts": {key: sum(key == "all" or row["result"] == key for row in rows)
                   for key in JOURNEY_CHIPS},
        "all": len(rows), "chip": chip, "chips": JOURNEY_CHIPS,
    }


def _content(params: MultiDict[str, str]) -> dict[str, Any]:
    story = _active_story()
    if story is None:
        return {"story": None, "presets": PRESET_LABELS}
    window = _window(story, params)
    choices = view.journey_languages(g.db, story["id"])
    selected = _selected(params, "language", choices)
    object_selected = _selected(params, "object-language", choices)
    journey_selected = _selected(params, "journey-language", choices)
    projections: dict[tuple[str, ...], Projection] = {}

    def read(languages: tuple[str, ...]) -> Projection:
        if languages not in projections:
            projections[languages] = Projection(
                g.db, story["id"], window.start_ms, window.end_ms, languages,
                as_of_ms=g.staff_wall_ms,
            )
        return projections[languages]

    overall = read(selected)
    objects = objects_table(read(object_selected or selected), params)
    journeys = journeys_table(read(journey_selected or selected), params)
    for table, override in ((objects, object_selected), (journeys, journey_selected)):
        table["has_journeys"] = bool(read(override or selected).journeys)
        table["languages"] = override
        table["differs"] = bool(override and set(override) != set(selected or choices))
        table["language_label"] = _language_line(override, choices)
    opened_today = (
        clock(overall.sessions[0][0], overall.timezone)
        if window.name == "today" and overall.sessions
        and overall.sessions[0][0] >= window.start_ms else ""
    )
    return {
        "opened_today": opened_today, "story": story, "window": window,
        "presets": PRESET_LABELS, "choices": choices,
        "today": view.day_at(g.staff_wall_ms, overall.timezone),
        "selected": selected, "language_label": _language_line(selected, choices),
        "live_since": (
            view.date_label(view.day_at(story["live_since_ms"], overall.timezone))
            if story["live_since_ms"] is not None else None
        ),
        "has_journeys": bool(overall.journeys), "engagement": view.engagement(overall),
        "charts": view.charts(overall, window) if overall.journeys else None,
        "object_table": objects, "journey_table": journeys,
        "split": overall.mystery_split(), "ended": len(overall.ended()),
        "outages": overall.outage_list(),
        "issue_count": len(overall.issues), "date_label": view.date_label,
    }


@reports_bp.get("/reports")
def overview() -> str:
    with read_snapshot(g.db):
        content = _content(MultiDict())
    return render_template("staff/reports.html", active="reports", **content)


@reports_bp.get("/api/reports")
def report_content() -> Response | tuple[Response, int]:
    try:
        with read_snapshot(g.db):
            content = _content(request.args)
    except ValueError as error:
        note(error)
        return jsonify({"error": str(error)}), 400
    return jsonify({"html": render_template("staff/report_content.html", **content)})


@reports_bp.get("/reports/issues")
def issue_history() -> str:
    story = _active_story()
    if story is None:
        abort(404)
    try:
        window = _window(story, request.args)
    except ValueError as error:
        note(error)
        abort(400)
    zone = installation(g.db)["timezone"]
    with read_snapshot(g.db):
        issues = [
            _issue_row(issue, zone)
            for issue in reversed(
                issues_in_range(g.db, story["id"], window.start_ms, window.end_ms)
            )
        ]
    order = request.args.get("sort", "raised_ms")
    if order not in {key for key, _ in ISSUE_COLUMNS}:
        order = "raised_ms"
    reverse = request.args.get("direction", "desc") == "desc"
    ordered = view.sort_rows(issues, order, reverse)
    return render_template(
        "staff/report_issues.html", active="reports", columns=ISSUE_COLUMNS, order=order,
        reverse=reverse, table=_page(ordered, request.args.get("page", 1, type=int) or 1),
        summary=issue_history_summary(
            len(issues),
            sum(issue["resolved_ms"] is None for issue in issues),
            view.dates_label(window.first, window.last),
        ),
    )


def issue_history_summary(total: int, unresolved: int, dates: str) -> str:
    if not total:
        return f"No issues raised from {dates}."
    raised = f"{total} {'issue' if total == 1 else 'issues'} raised from {dates}."
    if unresolved:
        return f"{raised} {unresolved} still open."
    if total == 1:
        return f"{raised} It is resolved."
    if total == 2:
        return f"{raised} Both are resolved."
    return f"{raised} All {total} are resolved."


def _issue_row(issue: dict[str, Any], zone: str) -> dict[str, Any]:
    if issue["object_id"]:
        subject = str(issue["object_name"] or "Object")
    elif issue["subject"] == "token":
        subject = f"Token {issue['token_number']}" if issue.get("token_number") else "Token"
    else:
        subject = "General"
    wording = issue_wording(issue, issue.get("token_number"))
    return {
        **issue, "subject_label": "–" if subject == "General" else subject, "wording": wording,
        "severity": SEVERITY[issue["level"]][0],
        "raised": view.date_label(view.day_at(issue["raised_ms"], zone)),
        "raised_time": clock(issue["raised_ms"], zone),
        "resolved": (view.date_label(view.day_at(issue["resolved_ms"], zone))
                     if issue["resolved_ms"] is not None else "Still open"),
        "resolved_time": (clock(issue["resolved_ms"], zone)
                          if issue["resolved_ms"] is not None else ""),
    }


@reports_bp.get("/reports/journeys/<key>")
def journey(key: str) -> str:
    data = _journey(key)
    if data is None:
        abort(404)
    return render_template("staff/report_journey.html", active="reports", **data)


@reports_bp.get("/api/reports/journeys/<key>")
def live_journey(key: str) -> Response:
    data = _journey(key)
    if data is None:
        abort(404)
    return jsonify({"html": render_template("staff/report_journey_detail.html", **data)})


def _journey(key: str) -> dict[str, Any] | None:
    story = _active_story()
    if story is None:
        return None
    with read_snapshot(g.db):
        return view.journey_detail_by_id(g.db, story["id"], key)


@reports_bp.post("/reports/export/<kind>")
def export_report(kind: str) -> tuple[Response, int]:
    if kind not in ("pdf", "csv"):
        abort(404)
    story = _active_story()
    if story is None:
        abort(404)
    try:
        params = request.form
        choices = view.journey_languages(g.db, story["id"])
        if not choices:
            return jsonify({"error": "No journeys yet."}), 400
        window = _window(story, params)
        settings = installation(g.db)
        job = report_downloads.Download(
            g.generation_root, story["id"], g.account["digest"], kind,
            window, (settings["paper"] or "Letter").lower(), settings["logo_digest"],
            g.staff_wall_ms, story["name"],
        )
        saved = {
            "story": story["id"], "range": window.name, "as_of_ms": g.staff_wall_ms,
            "from": window.first.isoformat(), "to": window.last.isoformat(),
            "languages": _selected(params, "language", choices),
            "object_languages": _selected(params, "object-language", choices),
            "journey_languages": _selected(params, "journey-language", choices),
            "find": params.get("object-find", "")[:256],
            "object_chip": params.get("object-chip", "all"),
            "sort": params.get("object-sort", ""),
            "reverse": params.get("object-direction") == "desc",
            "journey_chip": params.get("journey-chip", "all"),
        }
        identifier = report_downloads.start(job, saved)
    except ValueError as error:
        note(error)
        return jsonify({"error": str(error)}), 400
    except report_downloads.DownloadLimit as error:
        note(error)
        return jsonify({"error": "Too many recent downloads. Try again in a moment."}), 409
    except export_job.ExportBusy as error:
        note(error)
        return jsonify({"error": "Another export is preparing. Try again in a moment."}), 409
    return jsonify({"id": identifier}), 202


@reports_bp.get("/api/reports/export/<identifier>")
def export_status(identifier: str) -> Response:
    status, _ = _download(identifier)
    response = jsonify(status)
    response.cache_control.no_store = True
    return response


@reports_bp.get("/api/reports/export/<identifier>/file")
def export_file(identifier: str) -> Response:
    status, path = _download(identifier)
    if status["state"] != "ready":
        abort(409)
    with mutation(g.db):
        log_activity(
            g.db, g.staff_wall_ms, "report_downloaded",
            {
                "download": identifier,
                "kind": status.get("kind", ""),
                "filename": status["filename"],
            },
            actor_id=g.account["id"],
        )
    response = send_file(path, download_name=status["filename"], as_attachment=True, max_age=0)
    response.cache_control.no_store = True
    return response


def _download(identifier: str) -> tuple[dict[str, str], Path]:
    story = _active_story()
    if story is None:
        abort(404)
    found = report_downloads.status(
        g.generation_root, story["id"], g.account["digest"], identifier,
    )
    if found is None:
        abort(404)
    return found
