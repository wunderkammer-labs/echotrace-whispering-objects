import sqlite3

import pytest

from hub.services.exhibit import Exhibit
from hub.services.pairing import ATTEMPT_MS, begin, expire, receive, tag_for
from hub.services.sightings import HubRadio, Sighting, record
from hub.services.time import Moment
from hub.services.tokens import TokenError, Tokens, journey_lines, unseen_line
from hub.services.visits import classify_visit

THEN = Moment(1_780_000_000_000, 10, "boot", True)


def moment(gallery: sqlite3.Connection, offset_ms: int) -> Moment:
    return Moment(THEN.wall_ms + offset_ms, THEN.mono_ms + offset_ms, "boot", True)


def test_register_needs_a_number_and_a_free_beacon_and_tag(gallery: sqlite3.Connection) -> None:
    tokens = Tokens(gallery)
    assert tokens.register_errors("", "beacon-9") == ("number", "Enter the token's number.")
    assert tokens.register_errors("07", "beacon-9") == (
        "number",
        "Token 07 is already registered.",
    )
    assert tokens.register_errors("12", "") == ("beacon", "Enter the beacon ID.")
    assert tokens.register_errors("12", "beacon-07") == (
        "beacon",
        "That beacon is already registered.",
    )
    token_id = tokens.register("12", "beacon-12", "nfc-12", THEN)
    assert gallery.execute("SELECT state,status_ms FROM token WHERE id=?", (token_id,)).fetchone()[
        :
    ] == ("desk", THEN.wall_ms)
    with pytest.raises(TokenError, match="already registered"):
        tokens.register("12", "beacon-13", "nfc-13", THEN)
    with pytest.raises(TokenError, match="already registered"):
        tokens.register("13", "beacon-13", "nfc-07", THEN)


def test_check_out_records_the_language_and_the_visit(gallery: sqlite3.Connection) -> None:
    Exhibit(gallery).open("open", THEN)
    tokens = Tokens(gallery)
    journey = tokens.check_out("07", ids_fr(gallery), "take", THEN)
    row = gallery.execute(
        "SELECT state,status_ms FROM token WHERE number='07'"
    ).fetchone()
    assert row[:2] == ("out", THEN.wall_ms)
    visit = gallery.execute(
        "SELECT journey_id,generation,language_id FROM active_visit WHERE token_id="
        "(SELECT id FROM token WHERE number='07')"
    ).fetchone()
    assert visit[1] == 1
    assert visit[2] == gallery.execute(
        "SELECT checkout_language_id FROM journey WHERE id=?", (journey,)
    ).fetchone()[0]


def lang(gallery: sqlite3.Connection, tag: str) -> str:
    row = gallery.execute("SELECT id FROM language WHERE tag=?", (tag,)).fetchone()
    tag_id: str = row[0]
    return tag_id


def ids_fr(gallery: sqlite3.Connection) -> str:
    return lang(gallery, "fr")


def check_out_line(tokens: Tokens, number: str) -> str | None:
    line = tokens.checks(number)["check-out"]
    return None if line is None else line["message"]


def test_check_out_refuses_a_closed_exhibit_and_a_stray_token(gallery: sqlite3.Connection) -> None:
    tokens = Tokens(gallery)
    assert check_out_line(tokens, "07") == (
        "The exhibit is closed. Open the exhibit to check out tokens."
    )
    assert check_out_line(tokens, "99") == (
        "There's no token 99. Check the number on the token. If it's new, register it first."
    )
    tokens.retire("08", "retire", THEN)
    assert check_out_line(tokens, "08") == "Token 08 is retired and can't be checked out."
    with pytest.raises(TokenError, match="retired"):
        tokens.check_out("08", ids_fr(gallery), "take", THEN)
    Exhibit(gallery).open("open", THEN)
    tokens.check_out("07", ids_fr(gallery), "take", THEN)
    assert check_out_line(tokens, "07") == (
        "Token 07 is still checked out. It needs to be checked in before it can be used"
        " by another visitor."
    )


def test_check_in_wipes_the_visit_but_keeps_the_anonymous_journey(
    gallery: sqlite3.Connection,
) -> None:
    Exhibit(gallery).open("open", THEN)
    tokens = Tokens(gallery)
    tokens.check_out("07", ids_fr(gallery), "take", THEN)
    tokens.check_in("07", "back", moment(gallery, 60_000))
    tokens.check_in("07", "back-again", moment(gallery, 120_000))
    assert not gallery.execute("SELECT * FROM active_visit").fetchall()
    assert gallery.execute("SELECT result FROM journey").fetchone()[0] == "did_not_finish"
    assert gallery.execute("SELECT count(*) FROM journey").fetchone()[0] == 1
    assert gallery.execute("SELECT count(*) FROM daily_total").fetchone()[0] == 1


def test_two_tokens_do_not_share_a_visit(gallery: sqlite3.Connection) -> None:
    Exhibit(gallery).open("open", THEN)
    tokens = Tokens(gallery)
    tokens.check_out("07", ids_fr(gallery), "take", THEN)
    tokens.check_out("08", lang(gallery, "en"), "take-2", moment(gallery, 1_000))
    tokens.check_in("07", "back", moment(gallery, 60_000))
    left = gallery.execute("SELECT token_id FROM active_visit").fetchall()
    assert [row[0] for row in left] == [
        gallery.execute("SELECT id FROM token WHERE number='08'").fetchone()[0]
    ]
    counts = tokens.counts(tokens.rows(moment(gallery, 120_000)))
    assert counts["out"] == 1
    assert counts["desk"] == 1


def test_only_a_token_that_is_out_can_be_marked_lost(gallery: sqlite3.Connection) -> None:
    Exhibit(gallery).open("open", THEN)
    tokens = Tokens(gallery)
    with pytest.raises(TokenError, match="Only a token that is out"):
        tokens.mark_lost("07", "lose", THEN)
    tokens.check_out("07", ids_fr(gallery), "take", THEN)
    tokens.mark_lost("07", "lose", moment(gallery, 1_000))
    row = gallery.execute("SELECT state,status_ms FROM token WHERE number='07'").fetchone()
    assert row[0] == "lost"
    assert row[1] == THEN.wall_ms + 1_000


def test_retire_frees_the_beacon_and_the_tag_for_the_next_token(
    gallery: sqlite3.Connection,
) -> None:
    Exhibit(gallery).open("open", THEN)
    tokens = Tokens(gallery)
    tokens.check_out("07", ids_fr(gallery), "take", THEN)
    tokens.retire("07", "retire", moment(gallery, 1_000))
    assert gallery.execute("SELECT state FROM token WHERE number='07'").fetchone()[0] == "retired"
    assert not gallery.execute("SELECT * FROM token_pairing WHERE beacon_id='beacon-07'").fetchall()
    assert not gallery.execute("SELECT * FROM active_visit").fetchall()
    tokens.register("21", "beacon-07", "nfc-21", moment(gallery, 2_000))


def test_a_restored_token_must_be_settled_before_use(gallery: sqlite3.Connection) -> None:
    Exhibit(gallery).open("open", THEN)
    tokens = Tokens(gallery)
    tokens.check_out("07", ids_fr(gallery), "take", THEN)
    gallery.execute("UPDATE token SET reconcile=1 WHERE number='07'")
    assert check_out_line(tokens, "07") == (
        "Token 07 was restored from backup. Check it in, mark it lost or retire it"
        " before using it again."
    )


def test_heard_beacons_list_the_unregistered_ones_newest_first(
    gallery: sqlite3.Connection,
) -> None:
    record(gallery, "beacon-07", -60, 3000, THEN)
    record(gallery, "beacon-90", -80, 2600, moment(gallery, 1_000))
    record(gallery, "beacon-91", -50, None, moment(gallery, 2_000))
    beacons = Tokens(gallery).heard_beacons(moment(gallery, 3_000))
    assert [entry["beacon"] for entry in beacons] == ["beacon-91", "beacon-90"]
    assert beacons[0]["hand"] is True
    assert beacons[0]["battery"] is None
    assert beacons[1]["signal"] == "Weak signal."
    assert beacons[1]["battery"] == "Low"
    Tokens(gallery).register("22", "beacon-91", "nfc-22", moment(gallery, 4_000))
    assert [
        entry["beacon"] for entry in Tokens(gallery).heard_beacons(moment(gallery, 5_000))
    ] == ["beacon-90"]


def test_a_tag_read_before_the_beacon_is_heard_is_offered_to_the_next_attempt(
    gallery: sqlite3.Connection,
) -> None:
    receive(gallery, None, "nfc-early", THEN)
    attempt = begin(gallery, "beacon-12", moment(gallery, 1_000))
    assert tag_for(gallery, attempt) == "nfc-early"
    assert not gallery.execute("SELECT * FROM pending_tag").fetchall()


def test_a_reader_reply_binds_to_its_own_attempt_only(gallery: sqlite3.Connection) -> None:
    first = begin(gallery, "beacon-12", THEN)
    second = begin(gallery, "beacon-13", moment(gallery, 500))
    receive(gallery, second, "nfc-13", moment(gallery, 1_000))
    assert tag_for(gallery, first) is None
    assert tag_for(gallery, second) == "nfc-13"
    receive(gallery, first, "nfc-12", moment(gallery, 1_500))
    assert tag_for(gallery, first) == "nfc-12"


def test_attempts_and_held_tags_expire(gallery: sqlite3.Connection) -> None:
    attempt = begin(gallery, "beacon-12", THEN)
    receive(gallery, None, "nfc-old", THEN)
    later = moment(gallery, ATTEMPT_MS + 1)
    expire(gallery, later)
    assert tag_for(gallery, attempt) is None
    assert not gallery.execute("SELECT * FROM pending_tag").fetchall()


def test_a_sighting_is_kept_once_and_updated(gallery: sqlite3.Connection) -> None:
    record(gallery, "beacon-90", -60, 3000, THEN)
    record(gallery, "beacon-90", -70, 2600, moment(gallery, 1_000))
    row = gallery.execute(
        "SELECT rssi,battery_mv,seen_wall_ms FROM beacon_sighting WHERE beacon_id='beacon-90'"
    ).fetchone()
    assert row[:] == (-70, 2600, THEN.wall_ms + 1_000)


def test_rows_carry_the_battery_word_only_when_a_token_reports_one(
    gallery: sqlite3.Connection,
) -> None:
    tokens = Tokens(gallery)
    tokens.register("12", "beacon-12", "nfc-12", THEN)
    tokens.register("13", "beacon-13", "nfc-13", THEN)
    radio = HubRadio()
    radio.observe(Sighting("beacon-12", -50, THEN.mono_ms, 2700))
    tokens.absorb(radio, THEN)
    words = {row["number"]: row["battery"] for row in tokens.rows(THEN)}
    assert words["12"] == "Low"
    assert words["13"] is None


def test_a_still_checked_out_token_checks_nothing_out(gallery: sqlite3.Connection) -> None:
    Exhibit(gallery).open("open", THEN)
    tokens = Tokens(gallery)
    tokens.check_out("07", ids_fr(gallery), "take", THEN)
    with pytest.raises(TokenError, match="still checked out"):
        tokens.check_out("07", ids_fr(gallery), "take", moment(gallery, 60_000))
    assert gallery.execute("SELECT count(*) FROM active_visit").fetchone()[0] == 1
    assert gallery.execute("SELECT count(*) FROM journey").fetchone()[0] == 1


def test_a_duplicate_check_in_writes_one_summary(gallery: sqlite3.Connection) -> None:
    Exhibit(gallery).open("open", THEN)
    tokens = Tokens(gallery)
    tokens.check_out("07", ids_fr(gallery), "take", THEN)
    tokens.check_in("07", "first", moment(gallery, 60_000))
    tokens.check_in("07", "second", moment(gallery, 61_000))
    assert gallery.execute("SELECT count(*) FROM active_visit").fetchone()[0] == 0
    row = gallery.execute("SELECT result,end_reason,duration_ms FROM journey").fetchone()
    assert row[:] == ("did_not_finish", "checkin", 60_000)
    counted = gallery.execute(
        "SELECT count(*) FROM activity_log WHERE kind='token_checked_in'"
    ).fetchone()[0]
    assert counted == 1


def test_a_duplicate_mark_lost_writes_one_summary(gallery: sqlite3.Connection) -> None:
    Exhibit(gallery).open("open", THEN)
    tokens = Tokens(gallery)
    tokens.check_out("07", ids_fr(gallery), "take", THEN)
    tokens.mark_lost("07", "first", moment(gallery, 60_000))
    with pytest.raises(TokenError, match="marked lost"):
        tokens.mark_lost("07", "second", moment(gallery, 61_000))
    row = gallery.execute("SELECT result,end_reason FROM journey").fetchone()
    assert row[:] == ("did_not_finish", "lost")
    counted = gallery.execute(
        "SELECT count(*) FROM activity_log WHERE kind='token_marked_lost'"
    ).fetchone()[0]
    assert counted == 1


def test_an_unfinished_visit_ends_at_retirement_with_its_duration(
    gallery: sqlite3.Connection,
) -> None:
    Exhibit(gallery).open("open", THEN)
    tokens = Tokens(gallery)
    tokens.check_out("07", ids_fr(gallery), "take", THEN)
    tokens.retire("07", "retire", moment(gallery, 60_000))
    row = gallery.execute("SELECT result,end_reason,duration_ms FROM journey").fetchone()
    assert row[:] == ("did_not_finish", "retire", 60_000)
    assert gallery.execute("SELECT count(*) FROM active_visit").fetchone()[0] == 0
    assert gallery.execute("SELECT state FROM token WHERE number='07'").fetchone()[0] == "retired"
    counted = gallery.execute(
        "SELECT count(*) FROM activity_log WHERE kind='token_retired'"
    ).fetchone()[0]
    assert counted == 1


def test_a_finished_visit_keeps_its_result_and_duration_after_retirement(
    gallery: sqlite3.Connection,
) -> None:
    Exhibit(gallery).open("open", THEN)
    tokens = Tokens(gallery)
    journey_id = tokens.check_out("07", ids_fr(gallery), "take", THEN)
    journey = gallery.execute("SELECT * FROM journey WHERE id=?", (journey_id,)).fetchone()
    classify_visit(gallery, journey, "finished", "conclusion", moment(gallery, 30_000))
    tokens.retire("07", "retire", moment(gallery, 60_000))
    row = gallery.execute("SELECT result,end_reason,duration_ms FROM journey").fetchone()
    assert row[:] == ("finished", "conclusion", 30_000)
    totals = gallery.execute("SELECT finished,did_not_finish FROM daily_total").fetchone()
    assert totals[:] == (1, 0)


def test_the_journey_line_follows_the_visit_not_the_whisper_count() -> None:
    assert journey_lines("desk", 0, 4, [], False) == ["0 of 4 whispers", "Ready for a visitor"]
    assert journey_lines("out", 4, 4, [], True) == ["4 of 4 whispers", "Reached the conclusion"]
    assert journey_lines("out", 4, 4, [], False) == ["4 of 4 whispers"]
    assert journey_lines("out", 0, 4, ["A", "B", "C", "D"], False) == [
        "0 of 4 whispers",
        "Missing 4 whispers",
    ]
    assert journey_lines("out", 2, 4, ["A", "B"], False) == ["2 of 4 whispers", "Missing A, B"]


def test_the_unseen_chip_says_how_long() -> None:
    assert unseen_line(None) is None
    assert unseen_line(2 * 3_600_000 - 1) is None
    assert unseen_line(2 * 3_600_000 + 12 * 60_000) == "Not seen for 2 h"
    assert unseen_line(5 * 3_600_000) == "Not seen for 5 h"


def test_a_number_without_its_leading_zero_finds_the_token(gallery: sqlite3.Connection) -> None:
    tokens = Tokens(gallery)
    assert check_out_line(tokens, "7") == (
        "The exhibit is closed. Open the exhibit to check out tokens."
    )
    assert tokens.checks("7")["check-in"] == {
        "tone": "note",
        "code": "desk",
        "message": "Token 07 is already at the desk and is ready for the next visitor.",
    }
    with pytest.raises(TokenError, match="Token 07 is already registered"):
        tokens.register("7", "beacon-new", "nfc-new", THEN)


def test_check_in_explains_a_number_with_no_token(gallery: sqlite3.Connection) -> None:
    assert Tokens(gallery).checks("99")["check-in"] == {
        "tone": "error",
        "code": "no_token",
        "message": (
            "There's no token 99. Check the number on the token. If it's new, register it first."
        ),
    }
