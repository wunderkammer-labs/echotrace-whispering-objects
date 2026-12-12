import time
from pathlib import Path

import pytest
from flask.testing import FlaskClient

from hub.dashboard.staff import SESSION_COOKIE, application
from hub.db.store import connect
from hub.services.issues import badge, issue_text, open_issues
from hub.services.time import Moment
from scripts.staff_demo_server import seed


@pytest.fixture
def state_root(tmp_path: Path) -> Path:
    root = tmp_path / "state"
    seed(root, "ready")
    return root


@pytest.fixture
def client(state_root: Path) -> FlaskClient:
    return application(state_root).test_client()


def signed(client: FlaskClient) -> FlaskClient:
    client.set_cookie(SESSION_COOKIE, "session-1")
    return client


def test_pages_need_a_session(client: FlaskClient) -> None:
    for path in ("/", "/issues", "/api/status"):
        assert client.get(path).status_code == 401, path


def test_a_bad_session_cookie_is_refused(state_root: Path) -> None:
    client = application(state_root).test_client()
    client.set_cookie(SESSION_COOKIE, "not-a-session")
    assert client.get("/").status_code == 401


def test_an_expired_session_is_refused(state_root: Path) -> None:
    db = connect(state_root / "hub.db")
    db.execute("UPDATE staff_session SET expires_ms=0")
    db.commit()
    db.close()
    assert signed(application(state_root).test_client()).get("/").status_code == 401


def test_the_shell_shows_the_story_and_the_signed_in_person(client: FlaskClient) -> None:
    response = signed(client).get("/")
    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert 'data-staff-theme="default"' in body
    assert "The Lantern Case" in body
    assert "Dana Reyes" in body


def test_the_theme_follows_the_account(state_root: Path) -> None:
    db = connect(state_root / "hub.db")
    db.execute("UPDATE staff_account SET theme='high_contrast'")
    db.commit()
    db.close()
    body = signed(application(state_root).test_client()).get("/").get_data(as_text=True)
    assert 'data-staff-theme="high-contrast"' in body


def test_the_api_reports_the_same_badge_and_issues(state_root: Path) -> None:
    db = connect(state_root / "hub.db", readonly=True)
    now = Moment(wall_ms=int(time.time() * 1000), mono_ms=0, boot="", confirmed=False)
    expected_badge = badge(db, now)
    expected_issues = [issue_text(issue) for issue in open_issues(db)]
    db.close()
    payload = signed(application(state_root).test_client()).get("/api/status").get_json()
    assert payload["badge"]["open"] == expected_badge.open
    assert payload["badge"]["level"] == expected_badge.level
    assert payload["badge"]["desktop"] == expected_badge.text
    assert [issue["text"] for issue in payload["issues"]] == expected_issues


def test_polling_never_extends_the_idle_session(state_root: Path) -> None:
    db = connect(state_root / "hub.db", readonly=True)
    before = db.execute("SELECT last_activity_ms FROM staff_session").fetchone()[0]
    db.close()
    client = signed(application(state_root).test_client())
    client.get("/")
    client.get("/api/status")
    db = connect(state_root / "hub.db", readonly=True)
    after = db.execute("SELECT last_activity_ms FROM staff_session").fetchone()[0]
    db.close()
    assert after == before


def test_an_empty_day_says_nothing_needs_attention(client: FlaskClient) -> None:
    body = signed(client).get("/issues").get_data(as_text=True)
    assert "Nothing needs attention" in body


def test_open_issues_are_listed_with_their_level(tmp_path: Path) -> None:
    root = tmp_path / "state"
    seed(root, "fix-now")
    body = signed(application(root).test_client()).get("/issues").get_data(as_text=True)
    assert "Lantern Case is silent" in body
    assert "Fix now" in body
