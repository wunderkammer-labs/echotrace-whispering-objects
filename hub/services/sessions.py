import hashlib
import hmac
import secrets
import sqlite3
import threading

IDLE_MS = 30 * 60 * 1000
ABSOLUTE_MS = 7 * 24 * 60 * 60 * 1000
THROTTLE_WINDOW_MS = 10 * 60 * 1000
THROTTLE_FREE_ATTEMPTS = 3
THROTTLE_DELAY_CAP_S = 10

_lock = threading.Lock()
_failures: dict[tuple[str, str], list[int]] = {}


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


def csrf_matches(row: sqlite3.Row, token: str) -> bool:
    return bool(token) and hmac.compare_digest(row["csrf"], token)


def throttle_delay(username: str, address: str) -> float:
    with _lock:
        hits = _failures.get((username.lower(), address), [])
    if len(hits) <= THROTTLE_FREE_ATTEMPTS:
        return 0.0
    return min(float(len(hits) - THROTTLE_FREE_ATTEMPTS), float(THROTTLE_DELAY_CAP_S))


def record_failure(username: str, address: str, wall_ms: int) -> None:
    with _lock:
        old = _failures.get((username.lower(), address), [])
        hits = [hit for hit in old if wall_ms - hit <= THROTTLE_WINDOW_MS]
        hits.append(wall_ms)
        _failures[(username.lower(), address)] = hits


def clear_failures(username: str, address: str) -> None:
    with _lock:
        _failures.pop((username.lower(), address), None)


def reset_throttle() -> None:
    with _lock:
        _failures.clear()
