import json
import shutil
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass

from shared.incidents import shortened

READ_SECONDS = 30


class JournalUnavailable(OSError):
    pass


class JournalMissing(JournalUnavailable):
    pass


@dataclass(frozen=True)
class Line:
    cursor: str
    boot: str
    wall_ms: int
    mono_ms: int
    priority: int
    unit: str
    identifier: str
    pid: str
    message: str


def _text(value: object) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        if all(isinstance(part, int) and 0 <= part < 256 for part in value):
            return bytes(value).decode("utf-8", "replace")
        return "\n".join(_text(part) for part in value)
    return "" if value is None else str(value)


def entry(raw: str | bytes) -> dict[str, object]:
    row = json.loads(raw)
    if not isinstance(row, dict):
        raise ValueError("Expected a journal entry")
    return row


def readable(row: dict[str, object]) -> dict[str, str]:
    return {key: _text(value) for key, value in row.items()}


def parse(raw: str | bytes) -> Line:
    row = entry(raw)
    priority = _text(row.get("PRIORITY"))
    boot = _text(row.get("_BOOT_ID"))
    return Line(
        cursor=_text(row["__CURSOR"]),
        boot=f"{boot[:8]}-{boot[8:12]}-{boot[12:16]}-{boot[16:20]}-{boot[20:]}"
        if len(boot) == 32 else boot,
        wall_ms=int(_text(row["__REALTIME_TIMESTAMP"])) // 1000,
        mono_ms=int(_text(row.get("__MONOTONIC_TIMESTAMP") or "0")) // 1000,
        priority=int(priority) if priority.isdigit() and int(priority) < 8 else 6,
        unit=_text(row.get("_SYSTEMD_UNIT") or row.get("UNIT")),
        identifier=_text(row.get("SYSLOG_IDENTIFIER") or row.get("_COMM")),
        pid=_text(row.get("_PID") or row.get("SYSLOG_PID")),
        message=shortened(_text(row.get("MESSAGE"))),
    )


def command(*options: str) -> list[str]:
    program = shutil.which("journalctl")
    if program is None:
        raise JournalMissing("This device has no system journal.")
    return [program, "--no-pager", "--quiet", "--all", *options]


def lines(*options: str, limit: int) -> Iterator[Line]:
    with subprocess.Popen(
        command("--output=json", *options), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as reader:
        assert reader.stdout is not None and reader.stderr is not None
        count = 0
        for raw in reader.stdout:
            try:
                yield parse(raw)
            except (ValueError, KeyError):
                continue
            count += 1
            if count >= limit:
                reader.kill()
                return
        problem = reader.stderr.read().decode("utf-8", "replace").strip()
        if reader.wait(timeout=READ_SECONDS):
            raise JournalUnavailable(problem or "The system journal could not be read.")
