import io
import json
import re
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from flask.testing import FlaskClient

from hub.dashboard.staff import SESSION_COOKIE, application, current_database
from hub.db.store import connect
from hub.services import accounts, sessions
from scripts.staff_demo_server import DEMO_SESSION, seed


def fresh_client(tmp_path: Path) -> FlaskClient:
    root = tmp_path / "state"
    seed(root, "fresh")
    return application(root).test_client()


def csrf_of(page: str) -> str:
    match = re.search(r'name="csrf" value="([^"]+)"', page)
    assert match is not None
    return match.group(1)


def input_value(page: str, name: str) -> str:
    match = re.search(rf'<input[^>]*id="field-{name}"[^>]*>', page, re.S)
    assert match is not None
    value = re.search(r'value="([^"]*)"', match.group(0))
    return value.group(1) if value else ""


def backup(manifest: object) -> io.BytesIO:
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("backup.json", json.dumps(manifest))
    data.seek(0)
    return data


def test_a_setup_mistake_keeps_what_was_typed(tmp_path: Path) -> None:
    client = fresh_client(tmp_path)
    token = csrf_of(client.get("/setup").get_data(as_text=True))
    page = client.post(
        "/setup",
        data={
            "csrf": token,
            "full_name": "Dana Reyes",
            "email": "dana@museum.org",
            "password": "short",
        },
    ).get_data(as_text=True)
    assert input_value(page, "full_name") == "Dana Reyes"
    assert input_value(page, "email") == "dana@museum.org"
    assert input_value(page, "username") == "dana.reyes"
    assert "Use at least 10 characters." in page


def test_setup_closes_once_an_account_exists(tmp_path: Path) -> None:
    root = tmp_path / "state"
    seed(root, "ready")
    client = application(root).test_client()
    for path in ("/setup",):
        assert client.get(path).headers["Location"] == "/"
    client.set_cookie(SESSION_COOKIE, DEMO_SESSION)
    assert client.get("/setup").headers["Location"] == "/"
    response = client.post("/setup/restore", data={"csrf": "demo-csrf"})
    assert response.headers["Location"] == "/"


@pytest.mark.parametrize(
    "manifest",
    [
        {"story": "Lantern", "made_ms": 1, "version": "2.1.0-beta"},
        {"story": "Lantern", "made_ms": "soon", "version": "2.0.0"},
        {"story": "Lantern", "made_ms": True, "version": "2.0.0"},
        [1, 2, 3],
        {"made_ms": 1, "version": "2.0.0"},
    ],
)
def test_a_broken_backup_is_refused_plainly(tmp_path: Path, manifest: object) -> None:
    client = fresh_client(tmp_path)
    token = csrf_of(client.get("/setup").get_data(as_text=True))
    response = client.post(
        "/setup/restore",
        data={"csrf": token, "backup": (backup(manifest), "backup.zip")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 200
    assert "This file isn’t a complete echotrace backup." in response.get_data(as_text=True)


def test_a_newer_backup_and_a_good_backup(tmp_path: Path) -> None:
    client = fresh_client(tmp_path)
    token = csrf_of(client.get("/setup").get_data(as_text=True))
    newer_file = backup({"story": "L", "made_ms": 1, "version": "9.0"})
    newer = client.post(
        "/setup/restore",
        data={"csrf": token, "backup": (newer_file, "b.zip")},
        content_type="multipart/form-data",
    ).get_data(as_text=True)
    assert "This backup is from version 9.0, newer than this hub’s 2.0.0." in newer
    good = client.post(
        "/setup/restore",
        data={
            "csrf": token,
            "backup": (
                backup({"story": "Lantern", "made_ms": 1_793_000_000_000, "version": "2.0.0"}),
                "b.zip",
            ),
        },
        content_type="multipart/form-data",
    ).get_data(as_text=True)
    assert "Restore this backup?" in good
    assert "Lantern" in good


def test_an_empty_hub_has_no_accounts(tmp_path: Path) -> None:
    root = tmp_path / "state"
    seed(root, "fresh")
    db = connect(current_database(root))
    assert db.execute("SELECT count(*) FROM staff_account").fetchone()[0] == 0


def ready_client(tmp_path: Path) -> tuple[FlaskClient, Path]:
    root = tmp_path / "state"
    seed(root, "ready")
    sessions.reset_throttle()
    return application(root).test_client(), root


def log_in(client: FlaskClient, username: str, password: str, keep: bool = False) -> str:
    token = csrf_of(client.get("/login").get_data(as_text=True))
    data = {"csrf": token, "username": username, "password": password}
    if keep:
        data["keep"] = "on"
    response = client.post("/login", data=data)
    return response.headers.get("Location") or response.get_data(as_text=True)


def activity_kinds(root: Path) -> list[str]:
    db = connect(current_database(root))
    return [row[0] for row in db.execute("SELECT kind FROM activity_log ORDER BY rowid")]


def test_editing_your_details_keeps_you_logged_in(tmp_path: Path) -> None:
    client, root = ready_client(tmp_path)
    assert log_in(client, "dana.reyes", "lantern-demo-1") == "/"
    db = connect(current_database(root))
    accounts.update_details(
        db, wall_ms=1, account_id="account-1", full_name="Dana R. Reyes", email="d@m.org"
    )
    db.commit()
    assert client.get("/").status_code == 200


def test_choosing_a_password_keeps_keep_me_logged_in(tmp_path: Path) -> None:
    client, root = ready_client(tmp_path)
    db = connect(current_database(root))
    db.execute("UPDATE staff_account SET temporary_password=1 WHERE id='account-1'")
    db.commit()
    assert log_in(client, "dana.reyes", "lantern-demo-1", keep=True) == "/choose-password"
    token = csrf_of(client.get("/choose-password").get_data(as_text=True))
    response = client.post(
        "/choose-password",
        data={"csrf": token, "password": "a-new-password", "confirm": "a-new-password"},
    )
    assert response.headers["Location"] == "/"
    assert "Max-Age" in response.headers["Set-Cookie"]
    persistent = db.execute(
        "SELECT persistent FROM staff_session WHERE account_id='account-1'"
        " ORDER BY last_activity_ms DESC LIMIT 1"
    ).fetchone()[0]
    assert persistent == 1


def test_a_deactivated_login_is_refused_and_recorded(tmp_path: Path) -> None:
    client, root = ready_client(tmp_path)
    page = log_in(client, "priya.nair", "lantern-demo-1")
    assert "This account is deactivated. Ask an administrator to restore it." in page
    assert activity_kinds(root)[-1] == "login_failed"


def test_the_welcome_toast_shows_once(tmp_path: Path) -> None:
    client = fresh_client(tmp_path)
    token = csrf_of(client.get("/setup").get_data(as_text=True))
    response = client.post(
        "/setup",
        data={
            "csrf": token,
            "full_name": "Dana Reyes",
            "email": "dana@museum.org",
            "password": "lantern-demo-1",
        },
    )
    assert response.headers["Location"] == "/"
    welcome = "Welcome, Dana. Your account is ready."
    assert welcome in client.get("/").get_data(as_text=True)
    assert welcome not in client.get("/").get_data(as_text=True)


@pytest.mark.parametrize(
    ("target", "landing"),
    [("/issues", "/issues"), ("https://elsewhere.example/", "/"), ("//elsewhere", "/"), ("", "/")],
)
def test_the_theme_switch_stays_on_this_hub(target: str, landing: str, tmp_path: Path) -> None:
    client, _ = ready_client(tmp_path)
    client.set_cookie(SESSION_COOKIE, DEMO_SESSION)
    response = client.post(
        "/account/theme",
        data={"csrf": "demo-csrf", "next": target},
        headers={"Referer": "https://elsewhere.example/"},
    )
    assert response.headers["Location"] == landing


def test_logging_out_lands_on_a_plain_login(tmp_path: Path) -> None:
    client, _ = ready_client(tmp_path)
    client.set_cookie(SESSION_COOKIE, DEMO_SESSION)
    response = client.post("/logout", data={"csrf": "demo-csrf"})
    assert response.headers["Location"] == "/login"


def test_a_throttled_login_reads_like_a_wrong_password(tmp_path: Path) -> None:
    client, root = ready_client(tmp_path)
    for _ in range(4):
        log_in(client, "dana.reyes", "wrong-password")
    page = log_in(client, "dana.reyes", "lantern-demo-1")
    assert "That username and password don’t match. Check them and try again." in page
    assert activity_kinds(root).count("login_failed") == 4


def test_unknown_usernames_are_throttled_but_not_recorded(tmp_path: Path) -> None:
    client, root = ready_client(tmp_path)
    for _ in range(4):
        log_in(client, "nobody", "wrong-password")
    assert sessions.throttled("nobody", "127.0.0.1", int(time.time() * 1000))
    assert "login_failed" not in activity_kinds(root)


def test_two_session_cookies_are_refused(tmp_path: Path) -> None:
    _, root = ready_client(tmp_path)
    client = application(root).test_client(use_cookies=False)
    one = f"{SESSION_COOKIE}={DEMO_SESSION}"
    assert client.get("/", headers={"Cookie": one}).status_code == 200
    response = client.get("/", headers={"Cookie": f"{one}; {SESSION_COOKIE}=other"})
    assert response.headers["Location"] == "/login"


def test_staff_cookies_use_the_host_prefix(tmp_path: Path) -> None:
    client, _ = ready_client(tmp_path)
    client.get("/login")
    log_in(client, "dana.reyes", "lantern-demo-1", keep=True)
    response = client.post("/logout", data={"csrf": "x"})
    for header in response.headers.getlist("Set-Cookie"):
        assert header.startswith("__Host-")
        assert "Secure" in header and "Path=/" in header and "Domain" not in header


@pytest.mark.parametrize("token", ["", "wrong", "dåna"])
def test_every_form_refuses_a_missing_or_wrong_token(token: str, tmp_path: Path) -> None:
    signed_out, _ = ready_client(tmp_path)
    signed_out.get("/login")
    form = {"csrf": token, "username": "dana.reyes", "password": "lantern-demo-1"}
    assert signed_out.post("/login", data=form).status_code == 403
    signed_in, _ = ready_client(tmp_path / "signed-in")
    signed_in.set_cookie(SESSION_COOKIE, DEMO_SESSION)
    for path in ("/account/theme", "/logout"):
        assert signed_in.post(path, data={"csrf": token}).status_code == 403
    setup = fresh_client(tmp_path / "fresh")
    setup.get("/setup")
    for path in ("/setup", "/setup/restore", "/setup/restore/confirm"):
        assert setup.post(path, data={"csrf": token}).status_code == 403


def test_a_signed_out_token_does_not_work_once_signed_in(tmp_path: Path) -> None:
    client, _ = ready_client(tmp_path)
    signed_out_token = csrf_of(client.get("/login").get_data(as_text=True))
    log_in(client, "dana.reyes", "lantern-demo-1")
    assert client.post("/logout", data={"csrf": signed_out_token}).status_code == 403


def test_a_new_hub_dashboard_starts_with_the_story_note(tmp_path: Path) -> None:
    client = fresh_client(tmp_path)
    token = csrf_of(client.get("/setup").get_data(as_text=True))
    client.post(
        "/setup",
        data={
            "csrf": token,
            "full_name": "Dana Reyes",
            "email": "dana@museum.org",
            "password": "lantern-demo-1",
        },
    )
    page = client.get("/").get_data(as_text=True)
    assert "Closed. There is no story yet." in page
    assert "Start with your story" in page
    assert 'href="/story"' in page


def test_the_story_note_goes_once_the_story_has_an_object(tmp_path: Path) -> None:
    client, _ = ready_client(tmp_path)
    client.set_cookie(SESSION_COOKIE, DEMO_SESSION)
    assert "Start with your story" not in client.get("/").get_data(as_text=True)


def test_two_setups_at_once_create_one_administrator(tmp_path: Path) -> None:
    root = tmp_path / "state"
    seed(root, "fresh")
    app = application(root)
    clients = [app.test_client() for _ in range(4)]
    tokens = [csrf_of(client.get("/setup").get_data(as_text=True)) for client in clients]
    barrier = threading.Barrier(len(clients))

    def create(index: int) -> int:
        barrier.wait()
        response = clients[index].post(
            "/setup",
            data={
                "csrf": tokens[index],
                "full_name": f"Person {index}",
                "email": f"person{index}@museum.org",
                "password": "lantern-demo-1",
            },
        )
        return response.status_code

    with ThreadPoolExecutor(len(clients)) as pool:
        codes = list(pool.map(create, range(len(clients))))
    assert codes == [302] * len(clients)
    db = connect(current_database(root))
    assert db.execute("SELECT count(*) FROM staff_account").fetchone()[0] == 1
