import sqlite3
from pathlib import Path

import pytest

from hub.db.store import connect, migrate
from hub.services import accounts, sessions


@pytest.fixture
def db(tmp_path: Path) -> sqlite3.Connection:
    connection = connect(tmp_path / "hub.db")
    migrate(connection)
    return connection


def make_account(
    db: sqlite3.Connection, name: str, role: str = "staff", actor_id: str | None = None
) -> str:
    return accounts.create_account(
        db,
        wall_ms=1_000,
        full_name=name,
        email=f"{name.split()[0].lower()}@museum.org",
        role=role,
        password="a temporary password",
        temporary_password=True,
        actor_id=actor_id,
    )


def test_usernames_come_from_full_names() -> None:
    assert accounts.generate_username("Ana María O'Neil") == "ana.maria.oneil"
    assert accounts.generate_username("  ") == ""


def test_duplicate_usernames_are_numbered(db: sqlite3.Connection) -> None:
    first = make_account(db, "Dana Reyes")
    second = make_account(db, "Dana Reyes")
    usernames = [
        row[0] for row in db.execute("SELECT username FROM staff_account ORDER BY rowid")
    ]
    assert usernames == ["dana.reyes", "dana.reyes2"]
    assert accounts.unique_username(db, "Dana Reyes", exclude_id=first) == "dana.reyes"
    assert second != first


def test_usernames_keep_the_cap(db: sqlite3.Connection) -> None:
    long_name = " ".join(["Bartholomew"] * 12)
    make_account(db, long_name)
    make_account(db, long_name)
    usernames = [
        row[0] for row in db.execute("SELECT username FROM staff_account ORDER BY rowid")
    ]
    assert all(len(username) <= accounts.USERNAME_CAP for username in usernames)
    assert usernames[1] == usernames[0] + "2"


def test_passwords_are_stored_as_hashes(db: sqlite3.Connection) -> None:
    account_id = make_account(db, "Dana Reyes")
    stored = db.execute(
        "SELECT credential_hash FROM staff_account WHERE id=?", (account_id,)
    ).fetchone()[0]
    assert "password" not in stored
    assert stored.startswith("scrypt$")
    assert accounts.password_matches("a temporary password", stored)
    assert not accounts.password_matches("wrong", stored)
    assert not accounts.password_matches("", stored)


def test_password_rules(db: sqlite3.Connection) -> None:
    assert accounts.check_password("") == ["Choose a password."]
    assert accounts.check_password("ninechars") == ["Use at least 10 characters."]
    assert accounts.check_password("ten chars!") == []
    assert accounts.check_email("") == ["Enter your email address."]
    assert accounts.check_email("nope") == ["Enter an email address, like name@yourmuseum.org."]
    assert accounts.check_email("dana@yourmuseum.org") == []
    with pytest.raises(accounts.AccountError):
        accounts.create_account(
            db,
            wall_ms=1_000,
            full_name="",
            email="dana@yourmuseum.org",
            role="staff",
            password="a temporary password",
        )


def test_changing_a_password_ends_sessions(db: sqlite3.Connection) -> None:
    account_id = make_account(db, "Dana Reyes", "administrator")
    cookie = sessions.new_session(
        db, wall_ms=2_000, account_id=account_id, revision=0, persistent=False
    )
    assert sessions.signed_in(db, cookie, 2_000) is not None
    accounts.change_password(
        db,
        wall_ms=3_000,
        account_id=account_id,
        password="a new password",
        kind="password_changed",
    )
    assert sessions.signed_in(db, cookie, 3_000) is None


def test_deactivating_ends_sessions_and_keeps_one_administrator(
    db: sqlite3.Connection,
) -> None:
    first = make_account(db, "Dana Reyes", "administrator")
    second = make_account(db, "Sam Okafor", "administrator")
    cookie = sessions.new_session(
        db, wall_ms=2_000, account_id=first, revision=0, persistent=False
    )
    accounts.set_active(db, wall_ms=3_000, account_id=first, active=False, actor_id=second)
    assert sessions.signed_in(db, cookie, 3_000) is None
    with pytest.raises(accounts.AccountError, match="at least one active administrator"):
        accounts.set_active(db, wall_ms=4_000, account_id=second, active=False, actor_id=first)
    accounts.set_active(db, wall_ms=5_000, account_id=first, active=True, actor_id=second)
    assert accounts.active_administrator_names(db) == ["Dana Reyes", "Sam Okafor"]


def test_roles_cannot_leave_one_administrator(db: sqlite3.Connection) -> None:
    first = make_account(db, "Dana Reyes", "administrator")
    second = make_account(db, "Sam Okafor", "administrator")
    accounts.set_role(db, wall_ms=2_000, account_id=first, role="staff", actor_id=second)
    with pytest.raises(accounts.AccountError, match="at least one active administrator"):
        accounts.set_role(db, wall_ms=3_000, account_id=second, role="staff", actor_id=first)


def test_regenerating_a_username_uses_the_current_name(db: sqlite3.Connection) -> None:
    account_id = make_account(db, "Dana Reyes")
    db.execute(
        "UPDATE staff_account SET full_name='Dana Reed-Williams' WHERE id=?", (account_id,)
    )
    assert (
        accounts.regenerate_username(db, wall_ms=2_000, account_id=account_id, actor_id=account_id)
        == "dana.reedwilliams"
    )


def test_idle_sessions_end_after_thirty_minutes(db: sqlite3.Connection) -> None:
    account_id = make_account(db, "Dana Reyes")
    cookie = sessions.new_session(
        db, wall_ms=0, account_id=account_id, revision=0, persistent=False
    )
    assert sessions.signed_in(db, cookie, sessions.IDLE_MS - 1) is not None
    sessions.touch(db, cookie, sessions.IDLE_MS - 1)
    assert sessions.signed_in(db, cookie, 2 * sessions.IDLE_MS - 1) is not None
    assert sessions.signed_in(db, cookie, 2 * sessions.IDLE_MS + 1) is None


def test_kept_me_logged_in_ends_seven_days_after_signing_in(
    db: sqlite3.Connection,
) -> None:
    account_id = make_account(db, "Dana Reyes")
    cookie = sessions.new_session(
        db, wall_ms=0, account_id=account_id, revision=0, persistent=True
    )
    sessions.touch(db, cookie, sessions.IDLE_MS)
    assert sessions.signed_in(db, cookie, sessions.ABSOLUTE_MS - 1) is not None
    assert sessions.signed_in(db, cookie, sessions.ABSOLUTE_MS + 1) is None


def test_a_csrf_token_goes_with_each_session(db: sqlite3.Connection) -> None:
    account_id = make_account(db, "Dana Reyes")
    cookie = sessions.new_session(
        db, wall_ms=0, account_id=account_id, revision=0, persistent=False
    )
    row = sessions.signed_in(db, cookie, 0)
    assert row is not None
    second = sessions.new_session(
        db, wall_ms=0, account_id=account_id, revision=0, persistent=False
    )
    other = sessions.signed_in(db, second, 0)
    assert other is not None
    assert len(sessions.csrf_of(row)) >= 32
    assert sessions.csrf_of(row) != sessions.csrf_of(other)


def test_failed_logins_are_throttled_per_username_and_per_address() -> None:
    sessions.reset_throttle()
    for second in (1, 2, 3):
        sessions.record_failure("Dana.Reyes", "10.0.0.1", second * 1_000)
    assert not sessions.throttled("dana.reyes", "10.0.0.1", 3_000)
    sessions.record_failure("dana.reyes", "10.0.0.1", 4_000)
    assert sessions.throttled("dana.reyes", "10.0.0.9", 4_500)
    assert sessions.throttled("sam.okafor", "10.0.0.1", 4_500)
    assert not sessions.throttled("sam.okafor", "10.0.0.9", 4_500)
    assert not sessions.throttled("dana.reyes", "10.0.0.1", 5_000)
    sessions.clear_failures("dana.reyes")
    assert not sessions.throttled("dana.reyes", "10.0.0.9", 4_500)
    sessions.reset_throttle()


def test_the_throttle_wait_grows_and_is_capped() -> None:
    sessions.reset_throttle()
    for second in range(1, 21):
        sessions.record_failure("dana.reyes", "10.0.0.1", second * 1_000)
    assert sessions.throttled("dana.reyes", "10.0.0.1", 29_999)
    assert not sessions.throttled("dana.reyes", "10.0.0.1", 30_000)
    sessions.reset_throttle()


def test_activity_records_name_the_actor(db: sqlite3.Connection) -> None:
    actor = make_account(db, "Dana Reyes", "administrator")
    make_account(db, "Leo Martins", actor_id=actor)
    kinds = [row[0] for row in db.execute("SELECT kind FROM activity_log ORDER BY id")]
    actors = [row[0] for row in db.execute("SELECT actor_id FROM activity_log ORDER BY id")]
    assert kinds == ["account_added", "account_added"]
    assert actors == [None, actor]
