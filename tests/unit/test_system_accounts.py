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
    assert _last_login(at(2026, 11, 9, 15, 40), now, DETROIT) == "Monday, 3:40 pm"
    assert _last_login(at(2026, 11, 6, 8, 0), now, DETROIT) == "Friday, 8:00 am"
    assert _last_login(at(2026, 11, 5, 8, 0), now, DETROIT) == "November 5, 2026"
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


def account(tmp_path: Path, username: str) -> tuple[object, ...]:
    db = connect(current_database(tmp_path / "state"))
    row = db.execute(
        "SELECT full_name, username, email, role, active, temporary_password, revision"
        " FROM staff_account WHERE username=?",
        (username,),
    ).fetchone()
    return tuple(row) if row else ()


def save(client: FlaskClient, username: str, **fields: str) -> TestResponse:
    form = {"csrf": "demo-csrf", "role": "staff", "email": f"{username}@museum.org", **fields}
    return client.post(f"/system/accounts/{username}", data=form)


def test_saving_changes_returns_to_system_with_a_toast(tmp_path: Path) -> None:
    client = signed_in(tmp_path)
    response = save(client, "leo.martins", full_name="Leo Martins-Silva", role="administrator")
    assert response.headers["Location"] == "/system#staff-accounts"
    assert "Changes saved for Leo Martins-Silva." in client.get("/system").get_data(as_text=True)
    name, username, _, role, *_ = account(tmp_path, "leo.martins")
    assert (name, username, role) == ("Leo Martins-Silva", "leo.martins", "administrator")


def test_a_regenerated_username_is_applied_on_save(tmp_path: Path) -> None:
    client = signed_in(tmp_path)
    page = client.get("/system/accounts/priya.nair").get_data(as_text=True)
    assert "Made from the full name.</p>" in page
    save(client, "priya.nair", full_name="Priya Shah", regenerate="1")
    assert account(tmp_path, "priya.shah")[0] == "Priya Shah"
    assert account(tmp_path, "priya.nair") == ()


def test_resetting_a_password_sets_a_temporary_one_and_ends_their_sessions(
    tmp_path: Path,
) -> None:
    client = signed_in(tmp_path)
    before = int(str(account(tmp_path, "sam.okafor")[-1]))
    response = client.post(
        "/system/accounts/sam.okafor/reset-password",
        data={"csrf": "demo-csrf", "password": "museum-temp-7315"},
    )
    assert response.headers["Location"] == "/system/accounts/sam.okafor"
    page = client.get("/system/accounts/sam.okafor").get_data(as_text=True)
    assert "Sam Okafor’s password is reset." in page
    *_, temporary, revision = account(tmp_path, "sam.okafor")
    assert temporary == 1 and revision == before + 1


def test_a_short_reset_password_keeps_the_dialog_open(tmp_path: Path) -> None:
    page = signed_in(tmp_path).post(
        "/system/accounts/sam.okafor/reset-password",
        data={"csrf": "demo-csrf", "password": "short"},
    ).get_data(as_text=True)
    assert re.search(r'<dialog[^>]*id="reset-dialog"[^>]*data-open', page)
    assert "Use at least 10 characters." in page


def test_deactivating_and_restoring(tmp_path: Path) -> None:
    client = signed_in(tmp_path)
    client.post("/system/accounts/leo.martins/deactivate", data={"csrf": "demo-csrf"})
    page = client.get("/system/accounts/leo.martins").get_data(as_text=True)
    assert "Leo Martins’s account is deactivated." in page
    assert "This account is deactivated" in page
    assert "Deactivated. They can’t log in until the account is restored." in page
    client.post("/system/accounts/leo.martins/restore", data={"csrf": "demo-csrf"})
    page = client.get("/system/accounts/leo.martins").get_data(as_text=True)
    assert "Account restored for Leo Martins." in page
    assert account(tmp_path, "leo.martins")[4] == 1


def test_the_only_active_administrator_keeps_the_role(tmp_path: Path) -> None:
    client = signed_in(tmp_path)
    db = connect(current_database(tmp_path / "state"))
    db.execute("UPDATE staff_account SET role='staff' WHERE id='account-2'")
    db.commit()
    page = client.get("/system/accounts/dana.reyes").get_data(as_text=True)
    assert "Dana Reyes is the only active administrator." in page
    assert re.search(r'id="role-staff"[^>]*disabled', page)
    save(client, "dana.reyes", full_name="Dana Reyes", role="staff")
    client.post("/system/accounts/dana.reyes/deactivate", data={"csrf": "demo-csrf"})
    assert account(tmp_path, "dana.reyes")[3:5] == ("administrator", 1)


def test_an_unknown_account_is_not_found(tmp_path: Path) -> None:
    assert signed_in(tmp_path).get("/system/accounts/nobody").status_code == 404


def administrator_rules(client: FlaskClient) -> list[tuple[str, str]]:
    app = client.application
    return sorted(
        (rule.rule.replace("<username>", "priya.nair"), method)
        for rule in app.url_map.iter_rules()
        if rule.rule.startswith("/system/accounts")
        for method in (rule.methods or set()) & {"GET", "POST"}
    )


def every_account(tmp_path: Path) -> list[tuple[object, ...]]:
    db = connect(current_database(tmp_path / "state"))
    return [tuple(row) for row in db.execute("SELECT * FROM staff_account ORDER BY id")]


def test_staff_are_refused_every_account_address_and_nothing_changes(tmp_path: Path) -> None:
    client = signed_in(tmp_path, "staff")
    rules = administrator_rules(client)
    assert len(rules) == 7
    before = every_account(tmp_path)
    for path, method in rules:
        if method == "GET":
            assert client.get(path).headers["Location"] == "/", path
        else:
            form = {"csrf": "demo-csrf", "full_name": "Someone", "email": "a@b.org",
                    "role": "administrator", "password": "museum-temp-0001"}
            assert client.post(path, data=form).status_code == 403, path
    assert every_account(tmp_path) == before


def test_a_role_change_applies_on_the_next_request(tmp_path: Path) -> None:
    client = signed_in(tmp_path)
    assert client.get("/system/accounts/new").status_code == 200
    db = connect(current_database(tmp_path / "state"))
    db.execute("UPDATE staff_account SET role='staff' WHERE id='account-1'")
    db.commit()
    assert client.get("/system/accounts/new").headers["Location"] == "/"
