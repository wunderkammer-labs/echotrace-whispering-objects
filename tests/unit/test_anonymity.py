from collections.abc import Callable
from sqlite3 import Connection

import pytest

from hub.services.exhibit import Exhibit
from hub.services.time import Moment
from hub.services.visits import digest_request

START = Moment(1_780_000_000_000, 1000, "boot-a", True)
LATER = Moment(1_780_000_060_000, 61_000, "boot-a", True)
REGISTER_TABLES = {"token", "token_pairing"}
REPORT_TABLES = (
    "journey",
    "journey_object",
    "journey_step",
    "playback_fact",
    "playback_listener",
    "report_event",
    "placement_fact",
    "placement_missing",
    "daily_total",
    "issue_fact",
)


def tables(db: Connection) -> list[str]:
    return [
        row[0]
        for row in db.execute(
            "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
    ]


def cells(db: Connection, table: str) -> list[tuple[object, ...]]:
    return [tuple(row) for row in db.execute(f'SELECT * FROM "{table}"')]


def private_values(db: Connection, ids: dict[str, str], key: str) -> set[object]:
    token = ids[key]
    pairing = db.execute(
        "SELECT t.number,p.beacon_id,p.nfc_id FROM token t JOIN token_pairing p ON p.token_id=t.id"
        " WHERE t.id=?",
        (token,),
    ).fetchone()
    digests = {digest_request((token, ids[tag])) for tag in ("en", "fr")}
    return {token, *tuple(pairing), *digests}


def tables_holding(db: Connection, private: set[object]) -> list[str]:
    return [
        table
        for table in tables(db)
        if table not in REGISTER_TABLES
        and any(private.intersection(row) for row in cells(db, table))
    ]


def check_in(exhibit: Exhibit, token: str, now: Moment) -> None:
    exhibit.release("in", token, "checkin", now)


def mark_lost(exhibit: Exhibit, token: str, now: Moment) -> None:
    exhibit.release("lost", token, "lost", now)


def close(exhibit: Exhibit, token: str, now: Moment) -> None:
    exhibit.close("close", frozenset({token}), now)


@pytest.mark.parametrize("ending", [check_in, mark_lost, close])
def test_ending_a_visit_leaves_no_link_from_the_token_to_its_journey(
    gallery: Connection,
    ids: dict[str, str],
    ending: Callable[[Exhibit, str, Moment], None],
) -> None:
    exhibit = Exhibit(gallery)
    exhibit.open("open", START)
    journey = exhibit.check_out("out", ids["token_a"], ids["fr"], START)
    private = private_values(gallery, ids, "token_a")
    ending(exhibit, ids["token_a"], LATER)
    assert tables_holding(gallery, private) == []
    assert gallery.execute("SELECT 1 FROM journey WHERE id=?", (journey,)).fetchone()


def test_report_tables_never_hold_token_identifiers_during_a_visit(
    gallery: Connection,
    ids: dict[str, str],
) -> None:
    exhibit = Exhibit(gallery)
    exhibit.open("open", START)
    exhibit.check_out("out", ids["token_a"], ids["en"], START)
    private = private_values(gallery, ids, "token_a")
    for table in REPORT_TABLES:
        for row in cells(gallery, table):
            assert not private.intersection(row), table


def test_report_tables_have_no_token_or_staff_columns(gallery: Connection) -> None:
    for table in REPORT_TABLES:
        columns = {row[1] for row in gallery.execute(f'PRAGMA table_info("{table}")')}
        assert not {"token_id", "number", "beacon_id", "nfc_id", "actor_id"} & columns, table
        references = {row[2] for row in gallery.execute(f'PRAGMA foreign_key_list("{table}")')}
        assert not {"token", "token_pairing", "staff_account"} & references, table


def test_a_retried_checkout_after_its_visit_ended_is_refused(
    gallery: Connection,
    ids: dict[str, str],
) -> None:
    exhibit = Exhibit(gallery)
    exhibit.open("open", START)
    exhibit.check_out("out", ids["token_a"], ids["en"], START)
    exhibit.release("in", ids["token_a"], "checkin", LATER)
    with pytest.raises(ValueError, match="already ended"):
        exhibit.check_out("out", ids["token_a"], ids["en"], LATER)
    state = gallery.execute("SELECT state FROM token WHERE id=?", (ids["token_a"],)).fetchone()
    assert state[0] == "desk"
