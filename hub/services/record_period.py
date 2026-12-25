import json
import sqlite3
from dataclasses import dataclass

SAME_JUMP_MS = 10_000


@dataclass(frozen=True)
class Jump:
    before_ms: int
    after_ms: int


@dataclass(frozen=True)
class Period:
    start_ms: int
    end_ms: int
    jumps: tuple[Jump, ...]


def clock_jumps(db: sqlite3.Connection) -> list[Jump]:
    rows = db.execute(
        "SELECT context FROM diagnostic_record"
        " WHERE source='hub' AND event='clock_change' AND outcome='ok' ORDER BY id DESC"
    )
    jumps: list[Jump] = []
    for (context,) in rows:
        found = json.loads(context)
        jump = Jump(int(found["before_ms"]), int(found["after_ms"]))
        if not any(
            abs(jump.after_ms - known.after_ms) < SAME_JUMP_MS
            and abs(jump.before_ms - known.before_ms) < SAME_JUMP_MS for known in jumps
        ):
            jumps.append(jump)
    return jumps


def period(db: sqlite3.Connection, now_ms: int, length_ms: int) -> Period:
    start = earliest = now_ms - length_ms
    crossed = []
    for jump in clock_jumps(db):
        if jump.after_ms <= start:
            break
        start = jump.before_ms - (jump.after_ms - start)
        earliest = min(earliest, start)
        crossed.append(jump)
    return Period(earliest, now_ms, tuple(reversed(crossed)))
