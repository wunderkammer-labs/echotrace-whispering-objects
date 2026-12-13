import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from flask.testing import FlaskClient
from werkzeug.test import TestResponse

from hub.dashboard.staff import SESSION_COOKIE, _last_login, application, current_database
from hub.db.store import connect
from scripts.staff_demo_server import DEMO_SESSION, seed

DETROIT = "America/Detroit"


def signed_in(tmp_path: Path, role: str = "administrator") -> FlaskClient:
    root = tmp_path / "state"
    seed(root, "ready")
    db = connect(current_database(root))
    db.execute("UPDATE staff_account SET role=? WHERE id='account-1'", (role,))
    db.commit()
    client = application(root).test_client()
    client.set_cookie(SESSION_COOKIE, DEMO_SESSION)
    return client


def at(year: int, month: int, day: int, hour: int, minute: int) -> int:
    moment = datetime(year, month, day, hour, minute, tzinfo=ZoneInfo(DETROIT))
    return int(moment.timestamp() * 1000)


def test_administrators_see_every_account_in_the_order_they_were_added(tmp_path: Path) -> None:
    page = signed_in(tmp_path).get("/system").get_data(as_text=True)
    names = ["Dana Reyes", "Sam Okafor", "Priya Nair", "Leo Martins", "Ana Kowalski"]
    positions = [page.index(name) for name in names]
    assert positions == sorted(positions)
    assert "Now (you)" in page
    assert "Not yet" in page
    assert page.count(">Deactivated</span>") == 2
    assert "Showing 1–5 of 5" in page
    assert 'href="/system/accounts/new"' in page


def test_staff_see_system_without_staff_accounts(tmp_path: Path) -> None:
    page = signed_in(tmp_path, "staff").get("/system").get_data(as_text=True)
    assert "<h1" in page and ">System<" in page
    assert "staff-accounts" not in page
    assert "Add account" not in page


def test_staff_on_an_administrator_address_land_on_the_dashboard(tmp_path: Path) -> None:
    client = signed_in(tmp_path, "staff")
    response = client.get("/system/accounts/priya.nair")
    assert response.headers["Location"] == "/"
    notice = "Only administrators can open that page."
    assert notice in client.get("/").get_data(as_text=True)
    assert notice not in client.get("/").get_data(as_text=True)
    refused = client.post("/system/accounts/new", data={"csrf": "demo-csrf"})
    assert refused.status_code == 403


def test_last_login_reads_like_the_board() -> None:
    now = at(2026, 11, 12, 10, 0)
    assert _last_login(None, now, DETROIT) == "Not yet"
    assert _last_login(at(2026, 11, 12, 9, 2), now, DETROIT) == "Today, 9:02 am"
    assert _last_login(at(2026, 11, 11, 16, 12), now, DETROIT) == "Yesterday, 4:12 pm"
    assert _last_login(at(2026, 10, 1, 8, 0), now, DETROIT) == "October 1, 2026"


def add(client: FlaskClient, **fields: str) -> TestResponse:
    form = {"csrf": "demo-csrf", "role": "staff", **fields}
    return client.post("/system/accounts/new", data=form)


def test_adding_an_account_returns_to_system_with_a_toast(tmp_path: Path) -> None:
    client = signed_in(tmp_path)
    response = add(
        client, full_name="Leo Martins", email="leo2@museum.org", password="museum-temp-4821"
    )
    assert response.headers["Location"] == "/system#staff-accounts"
    page = client.get("/system").get_data(as_text=True)
    assert "Account added for Leo Martins." in page
    assert "leo.martins2" in page
    db = connect(current_database(tmp_path / "state"))
    row = db.execute(
        "SELECT role, temporary_password FROM staff_account WHERE username='leo.martins2'"
    ).fetchone()
    assert tuple(row) == ("staff", 1)
    assert db.execute("SELECT kind FROM activity_log ORDER BY rowid DESC").fetchone()[0] == (
        "account_added"
    )


def test_an_add_mistake_keeps_what_was_typed(tmp_path: Path) -> None:
    client = signed_in(tmp_path)
    page = add(
        client,
        full_name="Ana María O'Neil",
        email="not-an-email",
        password="short",
        role="administrator",
    ).get_data(as_text=True)
    assert "Enter an email address, like name@yourmuseum.org." in page
    assert "Use at least 10 characters." in page
    assert 'value="ana.maria.oneil"' in page
    assert 'value="Ana María O&#39;Neil"' in page
    assert re.search(r'id="role-administrator"[^>]*checked', page)
