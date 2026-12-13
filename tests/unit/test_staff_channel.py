from pathlib import Path

import pytest
from flask import Flask
from werkzeug.test import Client

from hub.dashboard.gateway import from_environment
from hub.dashboard.staff import SESSION_COOKIE, _client_address
from hub.proxy import proxy_headers
from scripts.staff_demo_server import DEMO_SESSION, seed

STAFF = {"Host": "echotrace.local", "X-Echotrace-Channel": "staff"}
PUBLIC = {"Host": "echotrace.local", "X-Echotrace-Channel": "public"}
DIRECT = {"Host": "echotrace.local"}
STAFF_PATHS = ["/", "/login", "/setup", "/system", "/account", "/static/css/base.css"]


@pytest.fixture
def web(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Client:
    root = tmp_path / "state"
    seed(root, "ready")
    monkeypatch.setenv("ECHOTRACE_STATE_ROOT", str(root))
    return Client(from_environment())


def test_staff_pages_answer_only_on_the_staff_channel(web: Client) -> None:
    assert web.get("/login", headers=STAFF).status_code == 200
    assert web.get("/static/css/base.css", headers=STAFF).status_code == 200
    for path in STAFF_PATHS:
        assert web.get(path, headers=PUBLIC).status_code == 404, path
        assert web.get(path, headers=DIRECT).status_code == 404, path


def test_staff_pages_refuse_another_host(web: Client) -> None:
    other = {**STAFF, "Host": "attacker.example"}
    assert web.get("/login", headers=other).status_code == 421


def test_http_submissions_are_refused_without_processing(web: Client) -> None:
    form = {"username": "dana.reyes", "password": "lantern-demo-1"}
    for headers in (PUBLIC, DIRECT):
        response = web.post("/login", headers=headers, data=form)
        assert response.status_code == 404
        assert "Set-Cookie" not in response.headers


def test_public_routes_neither_send_nor_honour_a_staff_session(web: Client) -> None:
    web.set_cookie(SESSION_COOKIE, DEMO_SESSION, domain="echotrace.local")
    response = web.get("/visit/anything", headers=PUBLIC)
    assert "Set-Cookie" not in response.headers
    assert web.get("/system", headers=PUBLIC).status_code == 404


def test_staff_responses_never_ask_for_https_everywhere(web: Client) -> None:
    for path in ("/", "/login", "/static/css/base.css"):
        assert "Strict-Transport-Security" not in web.get(path, headers=STAFF).headers


def test_staff_channel_does_not_reach_node_or_visitor_routes(web: Client) -> None:
    assert web.get("/node/v1/content/abc", headers=STAFF).status_code == 404
    assert web.get("/visit/anything", headers=STAFF).status_code == 404


def test_nginx_passes_the_computer_address_only_to_staff_pages() -> None:
    assert "X-Echotrace-Address $remote_addr;" in proxy_headers("staff")
    for channel in ("public", "node"):
        assert 'X-Echotrace-Address "";' in proxy_headers(channel)


def test_the_login_throttle_uses_the_address_nginx_passed() -> None:
    app = Flask(__name__)
    with app.test_request_context(headers={"X-Echotrace-Address": "192.168.1.20"}):
        assert _client_address() == "192.168.1.20"
