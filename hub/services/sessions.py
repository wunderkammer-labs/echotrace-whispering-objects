import hashlib
import secrets
import sqlite3
import threading

IDLE_MS = 30 * 60 * 1000
ABSOLUTE_MS = 7 * 24 * 60 * 60 * 1000
THROTTLE_WINDOW_MS = 10 * 60 * 1000
THROTTLE_FREE_ATTEMPTS = 3
THROTTLE_DELAY_CAP_S = 10

_lock = threading.Lock()
_failures: dict[str, list[int]] = {}
_recent_logins: dict[tuple[str, str], int] = {}


def digest_of(cookie: str) -> str:
    return hashlib.sha256(cookie.encode()).hexdigest()


def new_session(
    db: sqlite3.Connection, *, wall_ms: int, account_id: str, revision: int, persistent: bool
) -> str:
    cookie = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(32)
    expires = wall_ms + (ABSOLUTE_MS if persistent else IDLE_MS)
    db.execute(
        "INSERT INTO staff_session (digest, account_id, revision, last_activity_ms,"
        " expires_ms, persistent, csrf) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (digest_of(cookie), account_id, revision, wall_ms, expires, int(persistent), csrf),
    )
    return cookie


def signed_in(db: sqlite3.Connection, cookie: str, wall_ms: int) -> sqlite3.Row | None:
    if not cookie:
        return None
    row: sqlite3.Row | None = db.execute(
        """
        SELECT s.digest, s.csrf, s.last_activity_ms, s.expires_ms, s.persistent,
               a.id, a.username, a.full_name, a.email, a.role, a.theme,
               a.last_login_ms, a.temporary_password, a.revision
        FROM staff_session s JOIN staff_account a ON a.id=s.account_id
        WHERE s.digest=? AND a.active=1 AND s.revision=a.revision
        """,
        (digest_of(cookie),),
    ).fetchone()
    if row is None:
        return None
    limit = row["expires_ms"] if row["persistent"] else row["last_activity_ms"] + IDLE_MS
    if wall_ms > limit:
        db.execute("DELETE FROM staff_session WHERE digest=?", (row["digest"],))
        db.commit()
        return None
    return row


def touch(db: sqlite3.Connection, cookie: str, wall_ms: int) -> None:
    db.execute(
        "UPDATE staff_session SET last_activity_ms=?, expires_ms=?"
        " WHERE digest=? AND persistent=0",
        (wall_ms, wall_ms + IDLE_MS, digest_of(cookie)),
    )


def sign_out(db: sqlite3.Connection, cookie: str) -> None:
    db.execute("DELETE FROM staff_session WHERE digest=?", (digest_of(cookie),))


def csrf_of(row: sqlite3.Row) -> str:
    token: str = row["csrf"]
    return token


def _keys(username: str, address: str) -> tuple[str, str]:
    return (f"username:{username.lower()}", f"address:{address}")


def _recent(key: str, wall_ms: int) -> list[int]:
    return [hit for hit in _failures.get(key, []) if wall_ms - hit <= THROTTLE_WINDOW_MS]


def _wait_ms(hits: list[int]) -> int:
    extra = len(hits) - THROTTLE_FREE_ATTEMPTS
    return min(extra, THROTTLE_DELAY_CAP_S) * 1000 if extra > 0 else 0


def _logged_in_recently(username: str, address: str, wall_ms: int) -> bool:
    last = _recent_logins.get((username.lower(), address))
    return last is not None and wall_ms - last <= ABSOLUTE_MS


def remember_login(username: str, address: str, wall_ms: int) -> None:
    with _lock:
        for known in [
            known for known in _recent_logins if not _logged_in_recently(*known, wall_ms)
        ]:
            del _recent_logins[known]
        _recent_logins[(username.lower(), address)] = wall_ms


def throttled(username: str, address: str, wall_ms: int) -> bool:
    by_username, by_address = _keys(username, address)
    with _lock:
        known = _logged_in_recently(username, address, wall_ms)
        for key in (by_address,) if known else (by_username, by_address):
            hits = _recent(key, wall_ms)
            if hits and wall_ms < hits[-1] + _wait_ms(hits):
                return True
    return False


def record_failure(username: str, address: str, wall_ms: int) -> None:
    with _lock:
        for key in [key for key in _failures if not _recent(key, wall_ms)]:
            del _failures[key]
        for key in _keys(username, address):
            _failures[key] = [*_recent(key, wall_ms), wall_ms]


def clear_failures(username: str) -> None:
    with _lock:
        _failures.pop(_keys(username, "")[0], None)


def reset_throttle() -> None:
    with _lock:
        _failures.clear()
        _recent_logins.clear()
