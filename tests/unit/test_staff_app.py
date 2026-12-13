import time
from pathlib import Path

import pytest
from flask.testing import FlaskClient

from hub.dashboard.staff import SESSION_COOKIE, application, current_database
from hub.db.store import connect
from hub.services.issues import badge
from hub.services.time import Moment
from scripts.staff_demo_server import DEMO_SESSION, demo_application, seed


@pytest.fixture
def state_root(tmp_path: Path) -> Path:
    root = tmp_path / "state"
    seed(root, "ready")
    return root


@pytest.fixture
def client(state_root: Path) -> FlaskClient:
    return application(state_root).test_client()


def signed(client: FlaskClient) -> FlaskClient:
    client.set_cookie(SESSION_COOKIE, DEMO_SESSION)
    return client


def test_pages_need_a_session(client: FlaskClient, state_root: Path) -> None:
    for path in ("/", "/issues"):
        response = client.get(path)
        assert response.status_code == 302, path
        assert response.headers["Location"].endswith("/login"), path
    assert client.get("/api/status").status_code == 401
    assert demo_application(state_root).test_client().get("/components/buttons").status_code == 302


def test_a_bad_session_cookie_is_refused(state_root: Path) -> None:
    client = application(state_root).test_client()
    client.set_cookie(SESSION_COOKIE, "not-a-session")
    assert client.get("/").status_code == 302


def test_an_expired_session_is_refused(state_root: Path) -> None:
    db = connect(current_database(state_root))
    db.execute("UPDATE staff_session SET last_activity_ms=0")
    db.commit()
    db.close()
    response = signed(application(state_root).test_client()).get("/")
    assert response.status_code == 302
    assert "reason=expired" in response.headers["Location"]
    cookies = response.headers.getlist("Set-Cookie")
    assert any("__Host-echotrace_staff_returning" in line for line in cookies)


def test_a_stored_digest_is_not_a_session(state_root: Path) -> None:
    db = connect(current_database(state_root), readonly=True)
    digest = db.execute("SELECT digest FROM staff_session").fetchone()[0]
    db.close()
    client = application(state_root).test_client()
    client.set_cookie(SESSION_COOKIE, digest)
    assert client.get("/").status_code == 302


def test_a_deactivated_or_changed_account_is_refused(state_root: Path) -> None:
    for change in ("UPDATE staff_account SET active=0", "UPDATE staff_account SET revision=1"):
        seed(state_root, "ready")
        db = connect(current_database(state_root))
        db.execute(change)
        db.commit()
        db.close()
        response = signed(application(state_root).test_client()).get("/")
        assert response.status_code == 302, change


def test_the_story_name_shows_as_entered_and_follows_edits(state_root: Path) -> None:
    client = signed(application(state_root).test_client())
    assert '<span class="brand-story type-interface-small">The Lantern Case</span>' in (
        client.get("/").get_data(as_text=True)
    )
    db = connect(current_database(state_root))
    db.execute("UPDATE story SET name='the night ferry'")
    db.commit()
    db.close()
    assert '<span class="brand-story type-interface-small">the night ferry</span>' in (
        client.get("/").get_data(as_text=True)
    )


def test_the_shell_shows_the_story_and_the_signed_in_person(client: FlaskClient) -> None:
    response = signed(client).get("/")
    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert 'data-staff-theme="default"' in body
    assert "The Lantern Case" in body
    assert "Dana Reyes" in body


def test_the_theme_follows_the_account(state_root: Path) -> None:
    db = connect(current_database(state_root))
    db.execute("UPDATE staff_account SET theme='high_contrast'")
    db.commit()
    db.close()
    body = signed(application(state_root).test_client()).get("/").get_data(as_text=True)
    assert 'data-staff-theme="high-contrast"' in body


def test_the_api_reports_the_same_badge_and_issues(state_root: Path) -> None:
    db = connect(current_database(state_root), readonly=True)
    now = Moment(wall_ms=int(time.time() * 1000), mono_ms=0, boot="", confirmed=False)
    expected_badge = badge(db, now)
    db.close()
    payload = signed(application(state_root).test_client()).get("/api/status").get_json()
    assert payload["badge"]["open"] == expected_badge.open
    assert payload["badge"]["level"] == expected_badge.level
    assert payload["badge"]["desktop"] == expected_badge.text
    page = signed(application(state_root).test_client()).get("/issues").get_data(as_text=True)
    assert payload["issues_summary"] in page
    assert payload["issues_html"].strip() in page


def test_polling_never_extends_the_idle_session(state_root: Path) -> None:
    client = signed(application(state_root).test_client())
    client.get("/")
    db = connect(current_database(state_root), readonly=True)
    before = db.execute("SELECT last_activity_ms FROM staff_session").fetchone()[0]
    db.close()
    client.get("/api/status")
    client.get("/api/status")
    db = connect(current_database(state_root), readonly=True)
    after = db.execute("SELECT last_activity_ms FROM staff_session").fetchone()[0]
    db.close()
    assert after == before


def test_an_empty_day_says_nothing_needs_attention(client: FlaskClient) -> None:
    body = signed(client).get("/issues").get_data(as_text=True)
    assert "Nothing is wrong right now." in body
    assert "Nothing needs attention" in body
    assert "All 5 objects are checking in" in body


def test_open_issues_are_listed_with_their_level(tmp_path: Path) -> None:
    root = tmp_path / "state"
    seed(root, "fix-now")
    body = signed(application(root).test_client()).get("/issues").get_data(as_text=True)
    assert "Two open issues. The most serious comes first." in body
    assert body.index("Lantern Case has gone silent.") < body.index("Token 07’s battery is low.")
    assert "Fix now: 2 issues" in body


def test_only_listed_component_demos_are_served(state_root: Path) -> None:
    staff = signed(application(state_root).test_client())
    assert staff.get("/components/buttons").status_code == 404
    client = signed(demo_application(state_root).test_client())
    assert client.get("/components/buttons").status_code == 200
    assert client.get("/components/base").status_code == 404
    assert client.get("/components/missing").status_code == 404
