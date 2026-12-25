import atexit
import os
from collections.abc import Callable, Iterable
from contextlib import closing
from pathlib import Path
from typing import Any

from flask import Flask, Response, jsonify, request, send_file

from hub import __version__
from hub.dashboard import staff, web_records
from hub.dashboard.web_records import note
from hub.db.store import connect
from hub.services import object_join, restore_queue
from hub.services.assets import asset_path
from hub.services.generation import Generations
from hub.services.releases import VERSION
from hub.services.software_update import ARCHIVE
from hub.visitor import RestoreInProgress, is_public_path
from hub.visitor import blueprint as visitor_blueprint


def application(state_root: Path) -> Flask:
    app = Flask(__name__, static_folder=None)
    app.config["ECHOTRACE_STATE_ROOT"] = state_root
    app.register_blueprint(visitor_blueprint)
    web_records.watch(app)

    @app.errorhandler(RestoreInProgress)
    def restore_in_progress(_error: RestoreInProgress) -> Response:
        response = Response(status=503)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.after_request
    def public_headers(response: Response) -> Response:
        if request.headers.get("X-Echotrace-Channel") == "public":
            response.headers.setdefault("X-Content-Type-Options", "nosniff")
        return response

    @app.before_request
    def enforce_listener() -> Response | None:
        channel = request.headers.get("X-Echotrace-Channel")
        if request.host != "echotrace.local":
            return Response(status=421)
        if channel == "public":
            if request.method not in ("GET", "HEAD") or not is_public_path(request.path):
                return Response(status=404)
        elif channel == "node":
            if request.method not in ("GET", "HEAD") or not request.path.startswith("/node/v1/"):
                return Response(status=404)
        elif channel == "join":
            if request.method != "POST" or request.path != "/node/v1/join":
                return Response(status=404)
        elif channel is None or channel != "staff":
            return Response(status=404)
        elif is_public_path(request.path):
            return Response(status=404)
        return None

    @app.post("/node/v1/join")
    def join() -> Response:
        if request.headers.get("X-Echotrace-Channel") != "join":
            return Response(status=404)
        if request.content_length is None or request.content_length > 4_096:
            return Response(status=413)
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or set(data) != {"hostname", "code", "request"} or not all(
            isinstance(value, str) for value in data.values()
        ):
            return Response(status=400)
        generation = Generations(state_root)
        try:
            with generation.maintenance(shared=True):
                if generation.journal.exists() or restore_queue.pending(state_root).exists():
                    return Response(status=503)
                path = generation.path(generation.selected()) / "hub.db"
                with closing(connect(path)) as db:
                    result = object_join.submit(
                        db, data["hostname"], data["code"], data["request"].encode("ascii"),
                    )
                if result["state"] == "issued":
                    result["broker_ca"] = (state_root / "transport" / "broker-ca.pem").read_text(
                        encoding="ascii",
                    )
        except (BlockingIOError, FileNotFoundError) as error:
            note(error)
            return Response(status=503)
        except (ValueError, UnicodeError) as error:
            note(error)
            return Response(status=403)
        response = jsonify(result)
        response.headers["Cache-Control"] = "no-store"
        return response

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
        except (FileNotFoundError, ValueError) as error:
            note(error)
            return Response(status=404)
        db = connect(root / "hub.db", readonly=True)
        try:
            granted = db.execute(
                """
                SELECT 1 FROM node n JOIN object_node a ON a.node_id=n.id
                JOIN object o ON o.id=a.object_id AND o.removed_ms IS NULL
                JOIN installation i ON i.story_id=o.story_id
                JOIN content_revision c ON c.story_id=o.story_id AND (
                    c.current=1 OR EXISTS (SELECT 1 FROM placement_fact f
                        WHERE f.selected_revision_id=c.id AND f.node_id=n.id
                        AND f.removed_ms IS NULL)
                )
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

    @app.route("/node/v1/software/<version>", methods=["GET", "HEAD"])
    def software(version: str) -> Response:
        if request.headers.get("X-Echotrace-Channel") != "node" or not VERSION.fullmatch(version):
            return Response(status=404)
        identity = request.headers.get("X-Echotrace-Node")
        store = Generations(state_root)
        try:
            with store.maintenance(shared=True):
                if store.journal.exists() or restore_queue.pending(state_root).exists():
                    return Response(status=503)
                root = store.path(store.selected())
                with closing(connect(root / "hub.db", readonly=True)) as db:
                    enrolled = db.execute(
                        "SELECT 1 FROM node JOIN installation ON installation.id=1"
                        " WHERE node.id=? AND node.revoked=0 AND node.expected_release=?"
                        " AND installation.is_open=0",
                        (identity, __version__),
                    ).fetchone()
                path = root / ARCHIVE
                if not enrolled or version == __version__ or not path.is_file():
                    return Response(status=404)
                response = send_file(
                    path, mimetype="application/zip", as_attachment=True,
                    download_name=f"echotrace-{__version__}.zip",
                )
        except (BlockingIOError, FileNotFoundError, ValueError) as error:
            note(error)
            return Response(status=503)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Echotrace-Release"] = __version__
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
    saver = web_records.Saver(root)
    saver.start()
    atexit.register(saver.stop)
    return by_channel(application(root), staff.application(root))
