import json
import logging
import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from sqlite3 import Connection
from typing import Any

from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    make_response,
    redirect,
    render_template,
    request,
    send_file,
)
from werkzeug.exceptions import NotFound

from hub.db.store import connect
from hub.services import feed, visitor_assets, visitor_pages
from hub.services.assets import asset_path
from hub.services.generation import Generations
from hub.services.public_links import SHORT_LINK

blueprint = Blueprint("visitor", __name__, template_folder="templates")
LOGGER = logging.getLogger(__name__)
STATIC = Path(__file__).resolve().parent / "static"
SAFE_ID = r"[A-Za-z0-9_-]{1,128}"
SHORT_LINK_PATH = re.compile("^/" + SHORT_LINK.pattern[1:-1] + "/?$", re.IGNORECASE)
PUBLIC_PATH_PATTERNS = (
    re.compile(rf"^/visit/{SAFE_ID}$"),
    re.compile(rf"^/visit/mystery/{SAFE_ID}$"),
    re.compile(
        r"^/visit/static/(?:visitor\.css|visitor\.js|visitor-live\.js|visitor-tokens\.css)$"
    ),
    re.compile(r"^/visit/fonts/[A-Za-z0-9._-]+$"),
    re.compile(rf"^/visit/media/picture/{SAFE_ID}/[0-9a-f]{{64}}$"),
    re.compile(r"^/visit/media/logo/(?:echotrace|[0-9a-f]{64})$"),
    SHORT_LINK_PATH,
)
STATIC_FILES = {
    "visitor.css": "text/css",
    "visitor.js": "text/javascript",
    "visitor-live.js": "text/javascript",
    "visitor-tokens.css": "text/css",
}


class RestoreInProgress(Exception):
    pass


def is_public_path(path: str) -> bool:
    return any(pattern.fullmatch(path) for pattern in PUBLIC_PATH_PATTERNS)


@contextmanager
def _read_state() -> Iterator[tuple[Path, Connection]]:
    try:
        generations = Generations(current_app.config["ECHOTRACE_STATE_ROOT"])
        if generations.journal.exists():
            raise RestoreInProgress
        root = generations.path(generations.selected())
    except (FileNotFoundError, ValueError) as error:
        raise NotFound() from error
    db = connect(root / "hub.db", readonly=True)
    try:
        db.execute("BEGIN")
        yield root, db
    finally:
        db.close()


def _no_store(response: Response) -> Response:
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def _wants_html() -> bool:
    if request.args.get("format") == "json":
        return False
    return "text/html" in request.headers.get("Accept", "").lower()


def _unavailable(db: Connection, assets: Path, status: int = 404) -> Response:
    response = make_response(
        render_template(
            "visitor/unavailable.html",
            view=visitor_pages.unavailable_page(db, assets),
        ),
        status,
    )
    return _no_store(response)


@blueprint.get("/visit/<public_id>")
def transcript(public_id: str) -> Any:
    with _read_state() as (root, db):
        if visitor_pages.object_role(db, public_id) == "mystery":
            return redirect(f"/visit/mystery/{public_id}", code=301)
        view = visitor_pages.transcript_page(
            db,
            root / "assets",
            visitor_pages.TranscriptRequest(
                public_id=public_id,
                query_language=request.args.get("language", ""),
                cookie_language=request.cookies.get(visitor_pages.LANGUAGE_COOKIE, ""),
                accept_language=request.headers.get("Accept-Language", ""),
            ),
        )
        if view is None:
            return _unavailable(db, root / "assets")
        response = make_response(render_template("visitor/transcript.html", view=view))
        if view["cookie_language"] and request.method == "GET":
            response.set_cookie(
                visitor_pages.LANGUAGE_COOKIE,
                view["cookie_language"],
                path="/visit",
                httponly=True,
                samesite="Lax",
                secure=False,
            )
        return _no_store(response)


@blueprint.get("/<public_id>", strict_slashes=False)
def short_link(public_id: str) -> Any:
    public_id = public_id.lower()
    if not SHORT_LINK.fullmatch(public_id):
        abort(404)
    with _read_state() as (root, db):
        role = visitor_pages.object_role(db, public_id)
        if role is None:
            return _unavailable(db, root / "assets")
        target = f"/visit/mystery/{public_id}" if role == "mystery" else f"/visit/{public_id}"
        query = request.query_string.decode("latin-1")
        if query:
            target = f"{target}?{query}"
        return redirect(target, code=301)


@blueprint.get("/visit/mystery/<public_id>")
def mystery(public_id: str) -> Any:
    with _read_state() as (root, db):
        snapshot = feed.snapshot(db, root / "assets", public_id)
        if not _wants_html():
            if snapshot is None:
                return _no_store(Response(status=404))
            response = Response(json.dumps(snapshot), mimetype="application/json")
            return _no_store(response)
        if visitor_pages.object_role(db, public_id) != "mystery" or snapshot is None:
            return _unavailable(db, root / "assets")
        view = visitor_pages.mystery_page(
            db, root / "assets", public_id, snapshot,
            cookie_language=request.cookies.get(visitor_pages.LANGUAGE_COOKIE, ""),
        )
        if view is None:
            return _unavailable(db, root / "assets")
        return _no_store(make_response(render_template("visitor/mystery.html", view=view)))


@blueprint.get("/visit/static/<filename>")
def static_file(filename: str) -> Any:
    media = STATIC_FILES.get(filename)
    if media is None:
        abort(404)
    path = STATIC / filename
    if not path.is_file():
        abort(404)
    response = send_file(path, mimetype=media, conditional=True)
    response.headers["Cache-Control"] = "public, max-age=300"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@blueprint.get("/visit/fonts/<filename>")
def font_file(filename: str) -> Any:
    found = visitor_assets.public_font_file(filename)
    if found is None:
        abort(404)
    path, media = found
    response = send_file(path, mimetype=media, conditional=True)
    response.headers["Cache-Control"] = "public, max-age=86400"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@blueprint.get("/visit/media/picture/<public_id>/<digest>")
def picture(public_id: str, digest: str) -> Any:
    with _read_state() as (root, db):
        found = visitor_pages.public_picture(db, root / "assets", public_id, digest)
        if found is None:
            abort(404)
        path, media = found
        response = send_file(path, mimetype=media, conditional=True)
        response.headers["Cache-Control"] = "public, max-age=3600"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response


@blueprint.get("/visit/media/logo/<digest>")
def logo(digest: str) -> Any:
    with _read_state() as (root, db):
        hub = db.execute("SELECT logo_digest FROM installation WHERE id=1").fetchone()
        active = hub["logo_digest"] if hub is not None else None
        if digest != "echotrace" and digest != active:
            abort(404)
        source: Path | None = None
        reason = ""
        if digest != "echotrace" and active:
            try:
                source = asset_path(root / "assets", active)
                if not source.is_file():
                    source = None
                    reason = "missing"
            except (OSError, ValueError):
                source = None
                reason = "missing"
        if source is None:
            if digest != "echotrace":
                LOGGER.warning(
                    "visitor logo fallback digest=%s reason=%s", digest, reason or "missing"
                )
            source = visitor_assets.fallback_logo_path()
            fallback = True
        else:
            fallback = False
        try:
            data, media = visitor_assets.converted_logo(source, visitor_assets.OFF_WHITE)
        except (OSError, ValueError) as error:
            if fallback:
                raise NotFound() from None
            LOGGER.warning("visitor logo fallback digest=%s reason=%s", digest, error)
            fallback_source = visitor_assets.fallback_logo_path()
            data, media = visitor_assets.converted_logo(fallback_source, visitor_assets.OFF_WHITE)
        response = Response(data, mimetype=media)
        response.headers["Cache-Control"] = "public, max-age=3600"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response
