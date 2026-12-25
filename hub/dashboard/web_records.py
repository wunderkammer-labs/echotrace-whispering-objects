import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from threading import Event, Thread
from typing import Any

from flask import Blueprint, Flask, Response, abort, g, got_request_exception, request

from hub import __version__
from hub.dashboard.common import client_address
from hub.db.store import connect
from hub.services import incident_log
from hub.services.generation import Generations
from shared.incidents import RECORDER, capture_program_errors, record
from shared.mqtt_topics import fields, integer, named

BROWSER_PATH = "/api/browser-problems"
NODE_SOFTWARE = "/node/v1/software/"
BROWSER_LIMIT = 50
SAVE_SECONDS = 2
browser_bp = Blueprint("browser_problems", __name__)


def note(error: BaseException) -> None:
    record(
        "web", "action_error", "refused" if isinstance(error, ValueError) else "failed",
        error=error, repeats=True, method=request.method, path=request.path,
        username=_username(),
    )


def _username() -> str:
    account = g.get("account")
    return str(account["username"]) if account else ""


def _refusal(response: Response) -> str:
    tone, message = g.get("toast", ("", ""))
    if tone == "error":
        return str(message)
    if response.is_json and not response.direct_passthrough:
        body: Any = response.get_json(silent=True)
        if isinstance(body, dict) and body.get("error"):
            return str(body["error"])
        if isinstance(body, dict) and response.status_code >= 400:
            return str(body.get("message") or body.get("state") or "")
    return ""


def _finished(response: Response) -> Response:
    acting = request.method not in ("GET", "HEAD")
    refusal = _refusal(response)
    status = response.status_code
    if request.path == BROWSER_PATH and status < 400:
        return response
    if not acting and status < 400 and not refusal:
        return response
    outcome = "ok"
    if status >= 500 or (refusal and status < 400):
        outcome = "failed"
    elif status == 404 and request.path.startswith(NODE_SOFTWARE):
        outcome = "no_update"
    elif status >= 400:
        outcome = "refused"
    elif acting and status == 200 and response.mimetype == "text/html":
        outcome = "page_shown"
    record(
        "web", "action" if acting else "page", outcome, repeats=True, detail=refusal,
        method=request.method, path=request.path, query=request.query_string.decode("latin-1"),
        status=status, username=_username(), address=client_address(),
        channel=request.headers.get("X-Echotrace-Channel", ""),
        node=request.headers.get("X-Echotrace-Node", ""),
    )
    return response


def _crashed(_app: Flask, exception: BaseException, **_extra: object) -> None:
    record(
        "web", "page_error", "failed", error=exception, method=request.method, path=request.path,
        username=_username(),
    )
    exception.__dict__["already_recorded"] = True


def watch(app: Flask) -> None:
    app.after_request(_finished)
    got_request_exception.connect(_crashed, app)


@browser_bp.post(BROWSER_PATH)
def browser_problems() -> Response:
    try:
        rows = json.loads(request.form.get("problems", ""))
        if not isinstance(rows, list) or not 1 <= len(rows) <= BROWSER_LIMIT:
            raise ValueError("Expected a list of problems")
        checked = []
        for value in rows:
            row = fields(value)
            checked.append((
                named(row.get("event"), maximum=80), named(row.get("detail"), maximum=16_384),
                named(row.get("page"), maximum=2_000), integer(row.get("at_ms")),
                integer(row.get("count", 1), minimum=1),
            ))
    except ValueError:
        abort(400)
    for event, detail, page, at_ms, count in checked:
        record(
            "browser", event, "failed", detail=detail, count=count, page=page, at_ms=at_ms,
            username=_username(), browser=request.headers.get("User-Agent", ""),
        )
    return Response(status=204)


def save(root: Path, starting: bool = False, stopping: bool = False) -> bool:
    try:
        store = Generations(root)
        with store.maintenance(shared=True):
            path = store.path(store.selected()) / "hub.db"
            with closing(connect(path)) as db:
                if starting:
                    incident_log.started(db, "web", RECORDER, __version__)
                if stopping:
                    incident_log.stopped(db, "web", RECORDER)
                return incident_log.flush(db, RECORDER)
    except (OSError, ValueError, sqlite3.Error):
        return False


class Saver:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.stopping = Event()
        self.thread = Thread(target=self._run, name="record-saver", daemon=True)

    def start(self) -> None:
        capture_program_errors("web")
        self.thread.start()

    def stop(self) -> None:
        self.stopping.set()
        self.thread.join(timeout=2)
        save(self.root, stopping=True)

    def _run(self) -> None:
        begun = False
        while not self.stopping.is_set():
            started = time.monotonic()
            begun = save(self.root, starting=not begun) or begun
            self.stopping.wait(max(0.1, SAVE_SECONDS - (time.monotonic() - started)))
