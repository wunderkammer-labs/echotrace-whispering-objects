import re
import sqlite3
from collections.abc import Iterable, Iterator

REMOVED = "[removed]"
COLUMNS = {
    "staff_account": ("credential_hash",),
    "staff_session": ("digest", "csrf"),
    "staff_operation": ("request_digest",),
    "object_join": ("code_digest",),
    "routine_batch": ("staff_session",),
}
SHORTEST = 8
KEY_START = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")
KEY_END = re.compile(r"-----END [A-Z0-9 ]*PRIVATE KEY-----")
WHOLE_KEY = re.compile(KEY_START.pattern + r".*?" + KEY_END.pattern, re.DOTALL)
NAMED = re.compile(
    r"(?i)((?:psk|wpa[-_]psk|password|passwd|passphrase|csrf|__Host-echotrace_staff_session)"
    r"\\?[\"']?\s*[=:]\s*)(?:\\?\"[^\"]*\"|'[^']*'|[^\s\"',;&}]+)"
)


class Secrets:
    def __init__(self, values: Iterable[str] = ()) -> None:
        known = sorted({value for value in values if len(value) >= SHORTEST}, key=len, reverse=True)
        self.known = re.compile("|".join(map(re.escape, known))) if known else None

    @classmethod
    def of(cls, db: sqlite3.Connection) -> "Secrets":
        return cls(
            str(value) for table, columns in COLUMNS.items() for column in columns
            for (value,) in db.execute(f"SELECT {column} FROM {table} WHERE {column} IS NOT NULL")
        )

    def _line(self, text: str) -> str:
        text = NAMED.sub(lambda found: found[1] + REMOVED, text)
        return self.known.sub(REMOVED, text) if self.known else text

    def scrub(self, text: str) -> str:
        text = WHOLE_KEY.sub(REMOVED, text)
        opened = KEY_START.search(text)
        return self._line(text[:opened.start()] + REMOVED if opened else text)

    def lines(self, source: Iterable[str]) -> Iterator[str]:
        inside = False
        for line in source:
            if inside:
                ended = KEY_END.search(line)
                if ended is None:
                    continue
                inside, line = False, line[ended.end():]
            line = WHOLE_KEY.sub(REMOVED, line)
            if opened := KEY_START.search(line):
                inside, line = True, f"{line[:opened.start()]}{REMOVED}\n"
            yield self._line(line)
