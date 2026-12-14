import re
import sqlite3
import time
from pathlib import Path

from flask.testing import FlaskClient

from hub.dashboard.staff import SESSION_COOKIE, application, current_database
from hub.db.store import connect
from hub.services import pairing
from hub.services.time import Moment
from scripts.staff_demo_server import DEMO_SESSION, seed


def signed_in_client(tmp_path: Path, scenario: str = "tokens") -> FlaskClient:
    root = tmp_path / "state"
    seed(root, scenario)
    client = application(root).test_client()
    client.set_cookie(SESSION_COOKIE, DEMO_SESSION)
    return client


def db_for(tmp_path: Path) -> sqlite3.Connection:
    return connect(current_database(tmp_path / "state"))


def csrf_of(client: FlaskClient, path: str = "/tokens") -> str:
    match = re.search(r'name="csrf" value="([^"]+)"', client.get(path).get_data(as_text=True))
    assert match is not None
    return match.group(1)


def now_moment() -> Moment:
    return Moment(wall_ms=int(time.time() * 1000), mono_ms=0, boot="", confirmed=False)


def submit_button(page: str, form: str, submit: str) -> str:
    block = page.split(f'data-token-form="{form}"', 1)[1].split("</form>", 1)[0]
    match = re.search(rf"<button[^>]*{submit}[^>]*>", block)
    assert match is not None
    return match.group(0)


def test_the_tokens_page_lists_every_registered_token(tmp_path: Path) -> None:
    page = signed_in_client(tmp_path).get("/tokens").get_data(as_text=True)
    assert "Checked out: 12" in page
    assert "At the desk: 17" in page
    assert "Lost: 1" in page
    assert 'href="/tokens/register"' in page
    assert 'data-find="03"' in page
    assert 'data-find="80"' in page


def test_a_token_becomes_out_after_a_successful_check_out(tmp_path: Path) -> None:
    client = signed_in_client(tmp_path)
    response = client.post(
        "/tokens/check-out",
        data={"csrf": csrf_of(client), "check-out-number": "15", "language": "language-2"},
    )
    assert response.status_code == 302
    assert "Token 15 checked out in English." in client.get("/tokens").get_data(as_text=True)
    db = db_for(tmp_path)
    assert db.execute("SELECT state FROM token WHERE id='token-15'").fetchone()[0] == "out"
    assert db.execute(
        "SELECT count(*) FROM active_visit WHERE token_id='token-15'"
    ).fetchone()[0] == 1


def test_an_unknown_number_comes_back_with_the_reason_and_the_button_off(
    tmp_path: Path,
) -> None:
    client = signed_in_client(tmp_path)
    response = client.post(
        "/tokens/check-out",
        data={"csrf": csrf_of(client), "check-out-number": "99", "language": "language-2"},
    )
    assert response.headers["Location"] == "/tokens?check-out=99"
    page = client.get(response.headers["Location"]).get_data(as_text=True)
    assert "no token 99. Check the number on the token." in page
    assert 'data-token-line="check-out"' in page
    assert 'data-token-line-code="no_token"' in page
    assert "disabled" in submit_button(page, "check-out", 'data-token-submit="check-out"')


def test_a_closed_exhibit_refuses_to_check_out_and_says_so(tmp_path: Path) -> None:
    client = signed_in_client(tmp_path, "tokens-closed")
    response = client.post(
        "/tokens/check-out",
        data={"csrf": csrf_of(client), "check-out-number": "03", "language": "language-2"},
    )
    assert response.headers["Location"] == "/tokens?check-out=03"
    page = client.get(response.headers["Location"]).get_data(as_text=True)
    assert "The exhibit is closed. Open the exhibit to check out tokens." in page
    assert 'data-token-line-code="closed"' in page
    assert "disabled" in submit_button(page, "check-out", 'data-token-submit="check-out"')
    assert db_for(tmp_path).execute(
        "SELECT state FROM token WHERE id='token-03'"
    ).fetchone()[0] == "desk"


def test_a_token_at_the_desk_is_a_note_and_not_a_refusal(tmp_path: Path) -> None:
    client = signed_in_client(tmp_path)
    response = client.post(
        "/tokens/check-in", data={"csrf": csrf_of(client), "check-in-number": "15"}
    )
    assert response.headers["Location"] == "/tokens?check-in=15"
    page = client.get(response.headers["Location"]).get_data(as_text=True)
    assert "Token 15 is already at the desk and is ready for the next visitor." in page
    assert 'data-token-line-code="desk"' in page
    assert "disabled" in submit_button(page, "check-in", 'data-token-submit="check-in"')


def test_checking_in_ends_the_visit_and_offers_the_token_to_the_next_visitor(
    tmp_path: Path,
) -> None:
    client = signed_in_client(tmp_path)
    response = client.post(
        "/tokens/check-in", data={"csrf": csrf_of(client), "check-in-number": "03"}
    )
    page = client.get(response.headers["Location"]).get_data(as_text=True)
    assert "Token 03 checked in and is ready for the next visitor." in page
    db = db_for(tmp_path)
    assert (
        db.execute("SELECT count(*) FROM active_visit WHERE token_id='token-03'").fetchone()[0]
        == 0
    )
    assert db.execute("SELECT state FROM token WHERE id='token-03'").fetchone()[0] == "desk"


def test_only_a_token_that_is_out_can_be_marked_lost(tmp_path: Path) -> None:
    client = signed_in_client(tmp_path)
    db = db_for(tmp_path)
    visits_before = db.execute(
        "SELECT count(*) FROM active_visit WHERE token_id='token-30'"
    ).fetchone()[0]
    response = client.post(
        "/tokens/mark-lost", data={"csrf": csrf_of(client), "number": "30"}
    )
    page = client.get(response.headers["Location"]).get_data(as_text=True)
    assert "Only a token that is out can be marked lost." in page
    assert db.execute("SELECT state FROM token WHERE id='token-30'").fetchone()[0] == "lost"
    assert db.execute(
        "SELECT count(*) FROM active_visit WHERE token_id='token-30'"
    ).fetchone()[0] == visits_before
    response = client.post("/tokens/mark-lost", data={"csrf": csrf_of(client), "number": "03"})
    assert (
        "Token 03 marked lost."
        in client.get(response.headers["Location"]).get_data(as_text=True)
    )
    assert db.execute("SELECT state FROM token WHERE id='token-03'").fetchone()[0] == "lost"


def test_retiring_a_token_is_an_administrator_job(tmp_path: Path) -> None:
    admin = signed_in_client(tmp_path)
    response = admin.post("/tokens/retire", data={"csrf": csrf_of(admin), "number": "15"})
    assert "Token 15 retired." in admin.get(response.headers["Location"]).get_data(as_text=True)
    assert (
        db_for(tmp_path).execute("SELECT state FROM token WHERE id='token-15'").fetchone()[0]
        == "retired"
    )

    staff = signed_in_client(tmp_path, "tokens-staff")
    refusal = staff.post("/tokens/retire", data={"csrf": csrf_of(staff), "number": "21"})
    assert refusal.status_code == 403
    assert (
        db_for(tmp_path).execute("SELECT state FROM token WHERE id='token-21'").fetchone()[0]
        == "desk"
    )


def test_the_register_page_lists_the_beacons_heard_today(tmp_path: Path) -> None:
    page = signed_in_client(tmp_path).get("/tokens/register").get_data(as_text=True)
    assert "BC:2C:1A:9F:04:7E" in page
    assert "BC:2C:1A:9F:05:12" in page
    assert "BC:2C:1A:9F:04:6B" in page


def test_recently_registered_says_so_when_none_are_registered_today(
    tmp_path: Path,
) -> None:
    client = signed_in_client(tmp_path)
    db = db_for(tmp_path)
    db.execute("DELETE FROM activity_log WHERE kind='token_registered'")
    db.commit()
    page = client.get("/tokens/register").get_data(as_text=True)
    assert "Recently registered" in page
    assert "No tokens registered today." in page


def test_registering_waits_for_a_tag_read_and_then_pairs_the_token(
    tmp_path: Path,
) -> None:
    client = signed_in_client(tmp_path)
    attempt = client.post(
        "/tokens/register/attempt",
        data={"csrf": csrf_of(client, "/tokens/register"), "beacon": "BC:2C:1A:9F:04:7E"},
    ).get_json()["attempt"]
    assert client.get(f"/api/tokens/tag?attempt={attempt}").get_json() == {
        "tag": None,
        "object": None,
    }
    early = client.post(
        "/tokens/register",
        data={
            "csrf": csrf_of(client, "/tokens/register"),
            "number": "51",
            "beacon": "BC:2C:1A:9F:04:7E",
            "attempt": attempt,
        },
    )
    assert early.status_code == 400
    assert early.get_json()["field"] == "tag"
    assert "Place the token in the Mystery Object" in early.get_json()["error"]

    pairing.receive(db_for(tmp_path), attempt, "04:A2:2B:9A:1C:6B:80", now_moment(), "object-5")
    done = client.post(
        "/tokens/register",
        data={
            "csrf": csrf_of(client, "/tokens/register"),
            "number": "51",
            "beacon": "BC:2C:1A:9F:04:7E",
            "attempt": attempt,
        },
    )
    assert done.get_json() == {"ok": True}
    db = db_for(tmp_path)
    assert db.execute("SELECT state FROM token WHERE number='51'").fetchone()[0] == "desk"
    assert (
        db.execute(
            "SELECT count(*) FROM token_pairing WHERE nfc_id='04:A2:2B:9A:1C:6B:80'"
        ).fetchone()[0]
        == 1
    )


def test_a_number_or_beacon_already_in_use_is_refused_with_a_field(
    tmp_path: Path,
) -> None:
    client = signed_in_client(tmp_path)
    attempt = client.post(
        "/tokens/register/attempt",
        data={"csrf": csrf_of(client, "/tokens/register"), "beacon": "BC:2C:1A:9F:04:81"},
    ).get_json()["attempt"]
    pairing.receive(db_for(tmp_path), attempt, "04:A2:2B:9A:1C:7D:14", now_moment(), "object-5")
    refused = client.post(
        "/tokens/register",
        data={
            "csrf": csrf_of(client, "/tokens/register"),
            "number": "03",
            "beacon": "BC:2C:1A:9F:04:81",
            "attempt": attempt,
        },
    )
    assert refused.status_code == 400
    assert refused.get_json()["field"] == "number"
    assert "Token 03 is already registered." in refused.get_json()["error"]


def test_the_check_api_answers_both_forms_at_once(tmp_path: Path) -> None:
    client = signed_in_client(tmp_path)
    body = client.get("/api/tokens/check?number=03").get_json()
    assert body["check-out"]["tone"] == "warning"
    assert body["check-out"]["code"] == "out"
    assert body["check-in"] is None
    body = client.get("/api/tokens/check?number=99").get_json()
    assert body["check-out"]["code"] == "no_token"
    assert client.get("/api/tokens/tag?attempt=missing").get_json() == {
        "tag": None,
        "object": None,
    }


def test_the_still_checked_out_page_fills_check_in_and_marks_it_a_catch(
    tmp_path: Path,
) -> None:
    client = signed_in_client(tmp_path)
    page = client.get("/tokens?check-out=07").get_data(as_text=True)
    assert "Token 07 is still checked out." in page
    assert 'data-token-line-code="out"' in page
    assert "disabled" in submit_button(page, "check-out", 'data-token-submit="check-out"')
    check_in = page.split('data-token-form="check-in"', 1)[1].split("</form>", 1)[0]
    assert "data-token-catch" in check_in
    assert 'value="07"' in check_in


def test_a_lost_token_checks_out_directly(tmp_path: Path) -> None:
    client = signed_in_client(tmp_path)
    response = client.post(
        "/tokens/check-out",
        data={"csrf": csrf_of(client), "check-out-number": "30", "language": "language-2"},
    )
    assert response.headers["Location"] == "/tokens"
    db = db_for(tmp_path)
    assert db.execute("SELECT state FROM token WHERE number='30'").fetchone()[0] == "out"
    assert db.execute(
        "SELECT count(*) FROM active_visit v JOIN token t ON t.id=v.token_id WHERE t.number='30'"
    ).fetchone()[0] == 1


def test_a_retired_token_is_refused_at_check_in_with_its_line(tmp_path: Path) -> None:
    client = signed_in_client(tmp_path)
    client.post("/tokens/retire", data={"csrf": csrf_of(client), "number": "15"})
    response = client.post(
        "/tokens/check-in", data={"csrf": csrf_of(client), "check-in-number": "15"}
    )
    assert response.headers["Location"] == "/tokens?check-in=15"
    page = client.get(response.headers["Location"]).get_data(as_text=True)
    assert "Token 15 is retired and can&#39;t be checked in." in page
    assert "disabled" in submit_button(page, "check-in", 'data-token-submit="check-in"')


def test_the_empty_tokens_page_points_to_register(tmp_path: Path) -> None:
    client = signed_in_client(tmp_path)
    raw = sqlite3.connect(str(current_database(tmp_path / "state")))
    raw.execute("DELETE FROM token")
    raw.commit()
    raw.close()
    page = client.get("/tokens").get_data(as_text=True)
    assert "No tokens yet. Register a token first." in page
    assert "<tr data-find" not in page


def head_of_table(page: str) -> str:
    return page.split("<thead>", 1)[1].split("</thead>", 1)[0]


def test_one_language_hides_the_language_column(tmp_path: Path) -> None:
    client = signed_in_client(tmp_path)
    assert "Language" in head_of_table(client.get("/tokens").get_data(as_text=True))
    db = db_for(tmp_path)
    db.execute("UPDATE language SET published=0 WHERE tag='es'")
    db.commit()
    assert "Language" not in head_of_table(client.get("/tokens").get_data(as_text=True))


def test_no_battery_report_hides_the_battery_column(tmp_path: Path) -> None:
    client = signed_in_client(tmp_path)
    assert "Battery" in head_of_table(client.get("/tokens").get_data(as_text=True))
    db = db_for(tmp_path)
    db.execute("UPDATE token SET battery=NULL")
    db.commit()
    assert "Battery" not in head_of_table(client.get("/tokens").get_data(as_text=True))


def test_the_row_check_in_button_checks_the_token_in(tmp_path: Path) -> None:
    client = signed_in_client(tmp_path)
    page = client.get("/tokens").get_data(as_text=True)
    assert '<input type="hidden" name="check-in-number" value="03">' in page
    response = client.post(
        "/tokens/check-in", data={"csrf": csrf_of(client), "check-in-number": "03"}
    )
    assert response.headers["Location"] == "/tokens"
    assert db_for(tmp_path).execute(
        "SELECT state FROM token WHERE id='token-03'"
    ).fetchone()[0] == "desk"


def test_checking_in_a_number_with_no_token_says_so(tmp_path: Path) -> None:
    client = signed_in_client(tmp_path)
    response = client.post(
        "/tokens/check-in", data={"csrf": csrf_of(client), "check-in-number": "99"}
    )
    page = client.get(response.headers["Location"]).get_data(as_text=True)
    assert "There&#39;s no token 99." in page
    assert "disabled" in submit_button(page, "check-in", 'data-token-submit="check-in"')


def test_a_refused_mark_lost_shows_as_an_error(tmp_path: Path) -> None:
    client = signed_in_client(tmp_path)
    response = client.post("/tokens/mark-lost", data={"csrf": csrf_of(client), "number": "15"})
    page = client.get(response.headers["Location"]).get_data(as_text=True)
    assert 'class="toast toast-error" role="alert"' in page
    assert "Only a token that is out can be marked lost." in page


def test_the_forms_start_empty_in_the_main_language(tmp_path: Path) -> None:
    page = signed_in_client(tmp_path).get("/tokens").get_data(as_text=True)
    assert 'id="field-check-out-number" name="check-out-number" type="text" value=""' in page
    assert 'id="field-check-in-number" name="check-in-number" type="text" value=""' in page
    assert '<input type="hidden" name="language" value="language-2">' in page


def test_checking_in_after_the_catch_keeps_the_check_out_form(tmp_path: Path) -> None:
    client = signed_in_client(tmp_path)
    response = client.post(
        "/tokens/check-in",
        data={
            "csrf": csrf_of(client),
            "check-in-number": "07",
            "keep": "07",
            "language": "language-1",
        },
    )
    assert response.headers["Location"] == "/tokens?keep=07&language=language-1"
    page = client.get(response.headers["Location"]).get_data(as_text=True)
    assert 'name="check-out-number" type="text" value="07"' in page
    assert '<input type="hidden" name="language" value="language-1">' in page
    assert "still checked out" not in page


def test_a_journey_counts_every_whisper_in_the_story(tmp_path: Path) -> None:
    page = signed_in_client(tmp_path).get("/tokens").get_data(as_text=True)
    assert "4 of 4 whispers" in page
    assert "Reached the conclusion" in page
    assert "of 5 whispers" not in page
