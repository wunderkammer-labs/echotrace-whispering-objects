import io
import json
import re
import zipfile
from pathlib import Path

import pytest
from flask.testing import FlaskClient

from hub.dashboard.staff import SESSION_COOKIE, application, current_database
from hub.db.store import connect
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
