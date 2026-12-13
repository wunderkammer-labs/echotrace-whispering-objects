from pathlib import Path

from flask.testing import FlaskClient
from werkzeug.test import TestResponse

from hub.dashboard.staff import SESSION_COOKIE, application, current_database
from hub.db.store import connect
from hub.services import accounts
from scripts.staff_demo_server import DEMO_PASSWORD, DEMO_SESSION, seed

NEW_PASSWORD = "harbour-light-42"


def signed_in(tmp_path: Path) -> FlaskClient:
    root = tmp_path / "state"
    seed(root, "ready")
    client = application(root).test_client()
    client.set_cookie(SESSION_COOKIE, DEMO_SESSION)
    return client


def dana(tmp_path: Path) -> dict[str, object]:
    db = connect(current_database(tmp_path / "state"))
    row = db.execute("SELECT * FROM staff_account WHERE id='account-1'").fetchone()
    return dict(row)


def save(client: FlaskClient, **fields: str) -> TestResponse:
    form = {"csrf": "demo-csrf", "full_name": "Dana Reyes", "email": "dana.reyes@museum.org"}
    return client.post("/account", data={**form, **fields})


def test_your_account_shows_details_role_and_display(tmp_path: Path) -> None:
    page = signed_in(tmp_path).get("/account").get_data(as_text=True)
    assert "<h1" in page and "Your account</h1>" in page
    assert 'value="dana.reyes"' in page
    assert "Administrator</dd>" in page
    assert 'role="switch"' in page and " checked" not in page.split('role="switch"')[1][:80]


def test_saving_details_and_display_stays_on_the_page_with_a_toast(tmp_path: Path) -> None:
    client = signed_in(tmp_path)
    response = save(client, full_name="Dana Reyes-Moreau", high_contrast="on")
    assert response.headers["Location"] == "/account"
    page = client.get("/account").get_data(as_text=True)
    assert "Your changes are saved." in page
    assert 'data-staff-theme="high-contrast"' in page
    person = dana(tmp_path)
    assert (person["full_name"], person["theme"]) == ("Dana Reyes-Moreau", "high_contrast")


def test_a_wrong_current_password_saves_nothing(tmp_path: Path) -> None:
    client = signed_in(tmp_path)
    page = save(
        client,
        full_name="Someone Else",
        current_password="not-my-password",
        new_password=NEW_PASSWORD,
        confirm_password=NEW_PASSWORD,
    ).get_data(as_text=True)
    assert "That isn’t your current password." in page
    assert dana(tmp_path)["full_name"] == "Dana Reyes"


def test_the_new_password_must_be_long_enough_and_typed_twice(tmp_path: Path) -> None:
    client = signed_in(tmp_path)
    short = save(
        client, current_password=DEMO_PASSWORD, new_password="short", confirm_password="short"
    ).get_data(as_text=True)
    assert "Use at least 10 characters." in short
    different = save(
        client,
        current_password=DEMO_PASSWORD,
        new_password=NEW_PASSWORD,
        confirm_password="harbour-light-43",
    ).get_data(as_text=True)
    assert "Type the same password twice." in different


def test_a_new_password_keeps_this_device_and_logs_out_the_others(tmp_path: Path) -> None:
    client = signed_in(tmp_path)
    revision = int(str(dana(tmp_path)["revision"]))
    other = application(tmp_path / "state").test_client()
    other.set_cookie(SESSION_COOKIE, DEMO_SESSION)
    response = save(
        client,
        current_password=DEMO_PASSWORD,
        new_password=NEW_PASSWORD,
        confirm_password=NEW_PASSWORD,
    )
    assert any(SESSION_COOKIE in value for value in response.headers.getlist("Set-Cookie"))
    assert client.get("/account").status_code == 200
    assert other.get("/account").headers["Location"].startswith("/login")
    person = dana(tmp_path)
    assert person["revision"] == revision + 1
    assert accounts.password_matches(NEW_PASSWORD, str(person["credential_hash"]))


def activity_kinds(tmp_path: Path) -> list[str]:
    db = connect(current_database(tmp_path / "state"))
    return [row[0] for row in db.execute("SELECT kind FROM activity_log ORDER BY rowid")]


def test_only_real_changes_are_recorded_in_activity(tmp_path: Path) -> None:
    client = signed_in(tmp_path)
    save(client, high_contrast="on")
    assert "account_edited" not in activity_kinds(tmp_path)
    save(client, email="dana@museum.org")
    save(client, email="dana@museum.org", current_password=DEMO_PASSWORD,
         new_password=NEW_PASSWORD, confirm_password=NEW_PASSWORD)
    assert activity_kinds(tmp_path)[-2:] == ["account_edited", "password_changed"]
