import csv
import io
import json
import sqlite3
import zipfile
from collections.abc import Iterator
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from hub.services.diagnostics import DEVICE_LOG_DAYS
from hub.services.visits import installation

FIELDS = ("time", "source", "level", "event", "detail")


def date_range(db: sqlite3.Connection, now_ms: int) -> tuple[date, date]:
    zone = ZoneInfo(installation(db)["timezone"])
    today = datetime.fromtimestamp(now_ms / 1000, zone).date()
    return today - timedelta(days=DEVICE_LOG_DAYS - 1), today


def _cell(value: str) -> str:
    if value.lstrip()[:1] in ("=", "+", "-", "@") or value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value


def _entry(row: sqlite3.Row) -> tuple[str, str, str, str]:
    source = row["node_id"] or "Hub"
    level = "Information"
    event = str(row["kind"])
    detail = ""
    try:
        parsed = json.loads(row["details"] or "{}")
    except (TypeError, ValueError):
        parsed = {}
    if isinstance(parsed, dict):
        if isinstance(parsed.get("source"), str) and parsed["source"]:
            source = parsed["source"]
        if parsed.get("level") in ("Information", "Warning", "Error"):
            level = str(parsed["level"])
        elif event == "health":
            fault = parsed.get("fault")
            if fault not in (None, "none"):
                level = "Warning"
        if isinstance(parsed.get("detail"), str):
            detail = parsed["detail"]
        elif isinstance(parsed.get("message"), str):
            detail = parsed["message"]
        elif parsed:
            detail = json.dumps(parsed, sort_keys=True, allow_nan=False)
    return source, level, event, detail


def write(db: sqlite3.Connection, first: date, last: date, destination: Path) -> None:
    zone = ZoneInfo(installation(db)["timezone"])
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for offset in range((last - first).days + 1):
            day = first + timedelta(days=offset)
            start = datetime.combine(day, time.min, zone)
            end = datetime.combine(day + timedelta(days=1), time.min, zone)
            rows = db.execute(
                "SELECT occurred_ms,node_id,kind,details FROM device_log"
                " WHERE occurred_ms>=? AND occurred_ms<? ORDER BY occurred_ms,id",
                (int(start.timestamp() * 1000), int(end.timestamp() * 1000)),
            )
            first_row = rows.fetchone()
            with archive.open(f"{day.isoformat()}.csv", "w", force_zip64=True) as member:
                with io.TextIOWrapper(member, encoding="utf-8-sig", newline="") as stream:
                    writer = csv.writer(stream)
                    writer.writerow(FIELDS)
                    if first_row is not None:
                        for row in _rows(first_row, rows):
                            stamp = datetime.fromtimestamp(row[0] / 1000, zone).isoformat(
                                timespec="milliseconds"
                            )
                            source, level, event, detail = _entry(row)
                            writer.writerow((
                                stamp,
                                _cell(source),
                                level,
                                _cell(event),
                                _cell(detail),
                            ))


def _rows(first: sqlite3.Row, rest: sqlite3.Cursor) -> Iterator[sqlite3.Row]:
    yield first
    yield from rest
