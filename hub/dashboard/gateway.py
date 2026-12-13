import os
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from flask import Flask, Response, request, send_file

from hub.dashboard import staff
from hub.db.store import connect
from hub.services.assets import asset_path
from hub.services.generation import Generations


def application(state_root: Path) -> Flask:
    app = Flask(__name__, static_folder=None)

    @app.before_request
    def enforce_listener() -> Response | None:
        channel = request.headers.get("X-Echotrace-Channel")
        if request.host != "echotrace.local":
            return Response(status=421)
        if channel == "public":
            if request.method not in ("GET", "HEAD") or not request.path.startswith("/visit/"):
                return Response(status=404)
        elif channel == "node":
            if request.method not in ("GET", "HEAD") or not request.path.startswith("/node/v1/"):
                return Response(status=404)
        elif channel is None or channel != "staff":
            return Response(status=404)
        return None

    @app.get("/node/v1/content/<digest>")
    def content(digest: str) -> Response:
        if request.headers.get("X-Echotrace-Channel") != "node":
            return Response(status=404)
        identity = request.headers.get("X-Echotrace-Node")
        if not identity:
            return Response(status=403)
        try:
            generations = Generations(state_root)
            if generations.journal.exists():
                return Response(status=503)
            root = generations.path(generations.selected())
            path = asset_path(root / "assets", digest)
        except (FileNotFoundError, ValueError):
            return Response(status=404)
        db = connect(root / "hub.db", readonly=True)
        try:
            granted = db.execute(
                """
                SELECT 1 FROM node n JOIN object_node a ON a.node_id=n.id
                JOIN object o ON o.id=a.object_id AND o.removed_ms IS NULL
                JOIN installation i ON i.story_id=o.story_id
                JOIN content_revision c ON c.story_id=o.story_id AND c.current=1
                JOIN language l ON l.id=c.language_id AND l.published=1
                WHERE n.id=? AND n.revoked=0 AND (?=c.audio_digest OR ?=c.murmur_digest)
                AND ((c.object_id=o.id AND c.purpose!='prompt') OR
                     (o.role='mystery' AND c.purpose='prompt'))
                """,
                (identity, digest, digest),
            ).fetchone()
        finally:
            db.close()
        if granted is None:
            return Response(status=404)
        response = send_file(path, mimetype="application/octet-stream", conditional=True)
        response.headers["Cache-Control"] = "private, no-store"
        return response

    return app


WSGI = Callable[[dict[str, Any], Callable[..., Any]], Iterable[bytes]]
NOT_STAFF_PREFIXES = ("/node/", "/visit/")


def by_channel(gateway: WSGI, staff_pages: WSGI) -> WSGI:
    def serve(environ: dict[str, Any], start_response: Callable[..., Any]) -> Iterable[bytes]:
        for_staff = (
            environ.get("HTTP_X_ECHOTRACE_CHANNEL") == "staff"
            and environ.get("HTTP_HOST") == "echotrace.local"
            and not environ.get("PATH_INFO", "").startswith(NOT_STAFF_PREFIXES)
        )
        return (staff_pages if for_staff else gateway)(environ, start_response)

    return serve


def from_environment() -> WSGI:
    root = Path(os.environ["ECHOTRACE_STATE_ROOT"])
    return by_channel(application(root), staff.application(root))
