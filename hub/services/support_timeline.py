import json
import sqlite3
from collections.abc import Callable, Iterable, Iterator
from dataclasses import astuple, dataclass, fields
from pathlib import Path
from zoneinfo import ZoneInfo

from hub.services import activity_view, device_logs
from hub.services.record_period import Period
from shared.journal import Line

PRIORITIES = (
    "Emergency", "Alert", "Critical", "Error", "Warning", "Notice", "Information", "Debug",
)


@dataclass(frozen=True, kw_only=True)
class Event:
    at_ms: int
    received_ms: int | None = None
    time_certain: str = ""
    device: str = "hub"
    log: str
    level: str = "Information"
    component: str = ""
    event: str = ""
    outcome: str = ""
    reason: str = ""
    attempt: str = ""
    journey: str = ""
    count: int = 1
    context: str = ""
    detail: str = ""


COLUMNS = tuple(field.name for field in fields(Event))
Source = Callable[[sqlite3.Connection, Period], Iterator[Event]]


def journal_level(priority: int) -> str:
    return PRIORITIES[priority]


def journal_event(device: str, line: Line) -> Event:
    return Event(
        at_ms=line.wall_ms, device=device, log="system journal", level=PRIORITIES[line.priority],
        component=line.unit or line.identifier, event=line.identifier, detail=line.message,
    )


def diagnostics(db: sqlite3.Connection, period: Period) -> Iterator[Event]:
    for row in db.execute(
        "SELECT * FROM diagnostic_record WHERE max(occurred_ms,last_ms,received_ms)>=?",
        (period.start_ms,),
    ):
        yield Event(
            at_ms=row["occurred_ms"], received_ms=row["received_ms"],
            time_certain="yes" if row["time_certain"] else "no", device=row["source"],
            log="diagnostics", level=row["level"], component=row["component"],
            event=row["event"], outcome=row["outcome"], reason=row["reason"],
            attempt=row["attempt"], journey=str(json.loads(row["context"]).get("journey") or ""),
            count=row["count"], context=row["context"], detail=row["detail"],
        )


def device_log(db: sqlite3.Connection, period: Period) -> Iterator[Event]:
    for row in db.execute(
        "SELECT occurred_ms,node_id,kind,details FROM device_log WHERE occurred_ms>=?",
        (period.start_ms,),
    ):
        source, level, event, detail = device_logs.entry(row)
        yield Event(
            at_ms=row["occurred_ms"], device=row["node_id"] or "hub", log="device log",
            level=level, component=source, event=event, detail=detail, context=row["details"],
        )


def activity(db: sqlite3.Connection, period: Period) -> Iterator[Event]:
    for row in activity_view.entries(db, period.start_ms):
        yield Event(
            at_ms=row.occurred_ms, log="activity", component=row.actor, event=row.kind,
            context=row.details, detail=row.wording,
        )


def journals(db: sqlite3.Connection, period: Period) -> Iterator[Event]:
    for row in db.execute(
        "SELECT * FROM system_log WHERE max(occurred_ms,received_ms)>=?", (period.start_ms,),
    ):
        yield Event(
            at_ms=row["occurred_ms"], received_ms=row["received_ms"],
            time_certain="yes" if row["time_certain"] else "no", device=row["node_id"],
            log="system journal", level=PRIORITIES[row["priority"]],
            component=row["unit"] or row["identifier"], event=row["identifier"],
            detail=row["message"],
        )


def _span(
    log: str, table: str, begin: str, finish: str, started: str, ended: str, device: str = "'hub'",
    journey: str = "''", outcome: str = "''",
) -> Source:
    def read(db: sqlite3.Connection, period: Period) -> Iterator[Event]:
        for row in db.execute(
            f"SELECT *,{begin} AS begin_ms,{finish} AS finish_ms,{device} AS device_name,"
            f"{journey} AS journey_name,{outcome} AS outcome_name FROM {table}"
        ):
            kept = {
                key: row[key] for key in row.keys()
                if row[key] is not None and key not in (
                    "begin_ms", "finish_ms", "device_name", "journey_name", "outcome_name",
                )
            }
            for at_ms, event, outcome_name in (
                (row["begin_ms"], started, ""), (row["finish_ms"], ended, row["outcome_name"]),
            ):
                if at_ms is not None and at_ms >= period.start_ms:
                    yield Event(
                        at_ms=at_ms, device=row["device_name"] or "hub", log=log, event=event,
                        outcome=str(outcome_name or ""), journey=str(row["journey_name"] or ""),
                        context=json.dumps(kept, sort_keys=True),
                    )
    return read


def visitor_facts(db: sqlite3.Connection, period: Period) -> Iterator[Event]:
    for row in db.execute(
        "SELECT e.*,o.name AS object_name FROM report_event e LEFT JOIN object o"
        " ON o.id=e.object_id WHERE max(e.occurred_ms,e.received_ms)>=?", (period.start_ms,),
    ):
        yield Event(
            at_ms=row["occurred_ms"], received_ms=row["received_ms"], log="visitor events",
            component=row["object_name"] or "", event=row["kind"],
            journey=row["journey_id"] or "", context=json.dumps(
                {"id": row["id"], "object": row["object_id"], "language": row["language_id"]},
            ),
        )


NODE_OF_OBJECT = "(SELECT node_id FROM object_node WHERE object_id=playback_fact.object_id)"
SOURCES: dict[str, Source] = {
    "diagnostics": diagnostics,
    "device log": device_log,
    "activity": activity,
    "node system journals": journals,
    "visitor events": visitor_facts,
    "journeys": _span(
        "journeys", "journey", "checkout_ms",
        "coalesce(administrative_end_ms,observed_end_ms,conclusion_ms)", "journey_started",
        "journey_ended", journey="id", outcome="result",
    ),
    "playback": _span(
        "playback", "playback_fact", "started_ms", "ended_ms", "playback_started",
        "playback_ended", device=NODE_OF_OBJECT,
    ),
    "Mystery Object placements": _span(
        "placements", "placement_fact", "placed_ms", "removed_ms", "token_placed",
        "token_removed", device="node_id", journey="journey_id", outcome="outcome",
    ),
    "issues": _span(
        "issues", "issue_fact", "raised_ms", "resolved_ms", "issue_raised", "issue_resolved",
    ),
    "exhibit sessions": _span(
        "exhibit sessions", "exhibit_session", "opened_ms", "closed_ms", "exhibit_opened",
        "exhibit_closed", outcome="close_reason",
    ),
}


class Timeline:
    def __init__(self, file: Path) -> None:
        self.db = sqlite3.connect(file)
        self.db.execute(f"CREATE TABLE event ({','.join(COLUMNS)})")

    def add(self, events: Iterable[Event]) -> None:
        self.db.executemany(
            f"INSERT INTO event VALUES ({','.join('?' * len(COLUMNS))})", map(astuple, events),
        )

    def rows(self, zone: ZoneInfo) -> Iterator[list[object]]:
        for row in self.db.execute("SELECT * FROM event ORDER BY at_ms,rowid"):
            yield [stamp(row[0], zone), stamp(row[1], zone), *row[2:]]

    def close(self) -> None:
        self.db.close()


def stamp(at_ms: int | None, zone: ZoneInfo) -> str:
    return "" if at_ms is None else device_logs.stamp(at_ms, zone)
