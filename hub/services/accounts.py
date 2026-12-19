import functools
import hashlib
import hmac
import os
import re
import sqlite3
import unicodedata
from typing import Any

from hub.services.activity import log_activity

ROLES = ("administrator", "staff")
USERNAME_CAP = 40
PASSWORD_MIN = 10
SCRYPT_N = 32768
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_MAXMEM = 64 * 1024 * 1024
SALT_BYTES = 16


class AccountError(ValueError):
    pass


def by_username(db: sqlite3.Connection, username: str) -> sqlite3.Row | None:
    row: sqlite3.Row | None = db.execute(
        "SELECT id, username, full_name, email, role, active, credential_hash,"
        " temporary_password, revision, last_login_ms FROM staff_account WHERE username=?",
        (username.strip().lower(),),
    ).fetchone()
    return row


def generate_username(full_name: str) -> str:
    decomposed = unicodedata.normalize("NFKD", full_name)
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch)).lower()
    words = [re.sub(r"[^a-z0-9]", "", word) for word in plain.split()]
    room = USERNAME_CAP - 1
    return ".".join(word for word in words if word)[:room].rstrip(".")


def unique_username(db: sqlite3.Connection, full_name: str, exclude_id: str | None = None) -> str:
    base = generate_username(full_name)[: USERNAME_CAP - 1].rstrip(".")
    if not base:
        raise AccountError("Enter your full name.")
    taken = {
        row[0]
        for row in db.execute(
            "SELECT username FROM staff_account"
            + (" WHERE id != ?" if exclude_id else ""),
            (exclude_id,) if exclude_id else (),
        )
    }
    candidate = base
    number = 2
    while candidate in taken:
        suffix = str(number)
        candidate = base[: USERNAME_CAP - len(suffix)].rstrip(".") + suffix
        number += 1
    return candidate


def hash_password(password: str) -> str:
    salt = os.urandom(SALT_BYTES)
    digest = hashlib.scrypt(
        password.encode(),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        maxmem=SCRYPT_MAXMEM,
    )
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${digest.hex()}"


def password_matches(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt_hex, digest_hex = stored.split("$")
        if scheme != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        digest = hashlib.scrypt(
            password.encode(),
            salt=salt,
            n=int(n),
            r=int(r),
            p=int(p),
            maxmem=SCRYPT_MAXMEM,
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest.hex(), digest_hex)


@functools.cache
def _stand_in_hash() -> str:
    return hash_password(os.urandom(SALT_BYTES).hex())


def password_matches_account(password: str, account: sqlite3.Row | None) -> bool:
    stored = account["credential_hash"] if account is not None else _stand_in_hash()
    return password_matches(password, stored) and account is not None


def check_password(password: str) -> list[str]:
    errors = []
    if not password:
        errors.append("Choose a password.")
    elif len(password) < PASSWORD_MIN:
        errors.append("Use at least 10 characters.")
    return errors


def check_email(email: str) -> list[str]:
    if not email:
        return ["Enter your email address."]
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return ["Enter an email address, like name@yourmuseum.org."]
    return []


def check_full_name(full_name: str) -> list[str]:
    return [] if full_name.strip() else ["Enter your full name."]


def account_row(db: sqlite3.Connection, account_id: str) -> sqlite3.Row | None:
    row: sqlite3.Row | None = db.execute(
        "SELECT id, username, full_name, email, role, active, credential_hash,"
        " revision, theme, last_login_ms, temporary_password"
        " FROM staff_account WHERE id=?",
        (account_id,),
    ).fetchone()
    return row


def account_count(db: sqlite3.Connection) -> int:
    count: int = db.execute("SELECT count(*) FROM staff_account").fetchone()[0]
    return count


def active_administrator_ids(db: sqlite3.Connection) -> list[str]:
    return [
        row[0]
        for row in db.execute(
            "SELECT id FROM staff_account WHERE role='administrator' AND active=1"
        )
    ]


def create_account(
    db: sqlite3.Connection,
    *,
    wall_ms: int,
    full_name: str,
    email: str,
    role: str,
    password: str,
    temporary_password: bool = False,
    actor_id: str | None = None,
) -> str:
    errors = check_full_name(full_name) + check_email(email) + check_password(password)
    if role not in ROLES:
        errors.append("Choose a role.")
    if errors:
        raise AccountError(" ".join(errors))
    account_id: str = db.execute("SELECT hex(randomblob(16))").fetchone()[0].lower()
    db.execute(
        "INSERT INTO staff_account (id, username, full_name, email, role, credential_hash,"
        " temporary_password) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            account_id,
            unique_username(db, full_name, exclude_id=None),
            full_name.strip(),
            email.strip(),
            role,
            hash_password(password),
            int(temporary_password),
        ),
    )
    log_activity(db, wall_ms, "account_added", {"account": account_id}, actor_id=actor_id)
    return account_id


def update_details(
    db: sqlite3.Connection,
    *,
    wall_ms: int,
    account_id: str,
    full_name: str,
    email: str,
    theme: str | None = None,
    actor_id: str | None = None,
) -> None:
    errors = check_full_name(full_name) + check_email(email)
    if errors:
        raise AccountError(" ".join(errors))
    if theme is not None and theme not in ("default", "high_contrast"):
        raise AccountError("Choose a display preference.")
    before = db.execute(
        "SELECT full_name, email FROM staff_account WHERE id=?", (account_id,)
    ).fetchone()
    db.execute(
        "UPDATE staff_account SET full_name=?, email=?, theme=COALESCE(?, theme) WHERE id=?",
        (full_name.strip(), email.strip(), theme, account_id),
    )
    if before is None or tuple(before) != (full_name.strip(), email.strip()):
        log_activity(db, wall_ms, "account_edited", {"account": account_id}, actor_id=actor_id)


def set_theme(db: sqlite3.Connection, *, account_id: str, theme: str) -> None:
    if theme not in ("default", "high_contrast"):
        raise AccountError("Choose a display preference.")
    db.execute("UPDATE staff_account SET theme=? WHERE id=?", (theme, account_id))


def change_password(
    db: sqlite3.Connection,
    *,
    wall_ms: int,
    account_id: str,
    password: str,
    kind: str,
    actor_id: str | None = None,
) -> None:
    errors = check_password(password)
    if errors:
        raise AccountError(" ".join(errors))
    db.execute(
        "UPDATE staff_account SET credential_hash=?, temporary_password=0,"
        " revision=revision+1 WHERE id=?",
        (hash_password(password), account_id),
    )
    log_activity(db, wall_ms, kind, {"account": account_id}, actor_id=actor_id)


def reset_password(
    db: sqlite3.Connection, *, wall_ms: int, account_id: str, password: str, actor_id: str
) -> None:
    errors = check_password(password)
    if errors:
        raise AccountError(" ".join(errors))
    db.execute(
        "UPDATE staff_account SET credential_hash=?, temporary_password=1,"
        " revision=revision+1 WHERE id=?",
        (hash_password(password), account_id),
    )
    log_activity(db, wall_ms, "password_reset", {"account": account_id}, actor_id=actor_id)


def only_active_administrator(db: sqlite3.Connection, account_id: str) -> bool:
    return active_administrator_ids(db) == [account_id]


def set_role(
    db: sqlite3.Connection,
    *,
    wall_ms: int,
    account_id: str,
    role: str,
    actor_id: str,
) -> None:
    if role not in ROLES:
        raise AccountError("Choose a role.")
    row = account_row(db, account_id)
    if row is None:
        raise AccountError("This account no longer exists.")
    if role != row["role"]:
        keep_last_administrator(db, account_id, row)
        db.execute(
            "UPDATE staff_account SET role=?, revision=revision+1 WHERE id=?",
            (role, account_id),
        )
        log_activity(
            db, wall_ms, "role_changed",
            {"account": account_id, "old": row["role"], "new": role}, actor_id=actor_id,
        )


def keep_last_administrator(
    db: sqlite3.Connection, account_id: str, row: sqlite3.Row
) -> None:
    if row["role"] != "administrator" or not row["active"]:
        return
    if len(active_administrator_ids(db)) > 1:
        return
    raise AccountError("There must always be at least one active administrator.")


def set_active(
    db: sqlite3.Connection,
    *,
    wall_ms: int,
    account_id: str,
    active: bool,
    actor_id: str,
) -> None:
    row = account_row(db, account_id)
    if row is None:
        raise AccountError("This account no longer exists.")
    if not active:
        keep_last_administrator(db, account_id, row)
    db.execute(
        "UPDATE staff_account SET active=?, revision=revision+1 WHERE id=?",
        (int(active), account_id),
    )
    db.execute("DELETE FROM staff_session WHERE account_id=?", (account_id,))
    log_activity(
        db, wall_ms, "account_deactivated" if not active else "account_restored",
        {"account": account_id}, actor_id=actor_id,
    )


def regenerate_username(
    db: sqlite3.Connection, *, wall_ms: int, account_id: str, actor_id: str
) -> str:
    row = account_row(db, account_id)
    if row is None:
        raise AccountError("This account no longer exists.")
    username = unique_username(db, row["full_name"], exclude_id=account_id)
    db.execute("UPDATE staff_account SET username=? WHERE id=?", (username, account_id))
    log_activity(
        db, wall_ms, "username_regenerated",
        {"account": account_id, "old": row["username"], "new": username}, actor_id=actor_id,
    )
    return username


def listed_accounts(db: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = db.execute(
        "SELECT id, username, full_name, email, role, active, last_login_ms"
        " FROM staff_account ORDER BY rowid"
    ).fetchall()
    return [dict(row) for row in rows]


def active_administrator_names(db: sqlite3.Connection) -> list[str]:
    return [
        row[0]
        for row in db.execute(
            "SELECT full_name FROM staff_account WHERE role='administrator' AND active=1"
            " ORDER BY full_name COLLATE NOCASE"
        )
    ]
