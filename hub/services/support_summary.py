import sqlite3
from zoneinfo import ZoneInfo

from hub import __version__
from hub.services.record_period import Period
from hub.services.registry import READY_MS
from hub.services.support_timeline import stamp
from hub.services.visits import installation

EDGE_MS = 60_000
QUIET_MS = 35_000
LOSSES = ("records_lost", "evidence_lost", "records_not_carried", "store_replaced")
FILES = """\
summary.txt                 Current state, open issues, errors and restarts. Start here.
timeline.csv                Every event from every log below, in time order. "received" is when
                            the hub got it. "time_certain" is no when the time is an estimate.
device-log.csv              The Device log, with token numbers.
activity.csv                The Activity log, with staff names.
diagnostics/                What the hub, each node and staff browsers recorded, with reasons,
                            full error text and tracebacks. One file for each device.
system/hub/, system/<node>/ The system journal, web server and broker logs, and a snapshot of the
                            device: services, processes, storage, network, Bluetooth, packages.
database/                   Every table on the hub.
configuration/              Versions, settings sent to each node, service and web server settings,
                            certificate dates, and every audio, picture and transcript file with
                            its size and whether each node has it.
system.json                 The state of the hub and nodes when this file was made.
"""


def nodes(db: sqlite3.Connection) -> list[str]:
    return [str(row[0]) for row in db.execute("SELECT id FROM node ORDER BY id")]


def _state(seen_ms: int | None, now_ms: int) -> str:
    if seen_ms is None:
        return "never connected"
    quiet_ms = now_ms - seen_ms
    if quiet_ms >= READY_MS:
        return "offline"
    return "online" if quiet_ms < QUIET_MS else f"not heard from for {quiet_ms // 1000} seconds"


def devices(db: sqlite3.Connection, now_ms: int, zone: ZoneInfo) -> list[dict[str, object]]:
    found = []
    for row in db.execute(
        "SELECT n.id,n.role,n.revoked,o.name AS object,s.release,s.seen_ms,s.fault,s.uptime_s,"
        "s.temp_mc,s.disk_free_bytes,s.memory_used_bytes,s.settings_epoch,s.content_epoch,"
        "s.gate_rev,s.eligibility_epoch FROM node n LEFT JOIN node_state s ON s.node_id=n.id"
        " LEFT JOIN object_node a ON a.node_id=n.id LEFT JOIN object o ON o.id=a.object_id"
        " ORDER BY n.id"
    ):
        seen = row["seen_ms"]
        found.append({
            **dict(row), "revoked": bool(row["revoked"]), "state": _state(seen, now_ms),
            "last_contact": stamp(seen, zone),
        })
    return found


def _section(title: str, lines: list[str]) -> str:
    return "\n".join([title, "=" * len(title), *(lines or ["None."]), "", ""])


def _device_lines(db: sqlite3.Connection, now_ms: int, zone: ZoneInfo) -> list[str]:
    return [
        f"{row['id']}: {row['object'] or 'no object'}, {row['state']},"
        f" last contact {row['last_contact'] or 'never'}, version {row['release'] or 'unknown'},"
        f" fault {row['fault'] or 'none'}{', access removed' if row['revoked'] else ''}"
        for row in devices(db, now_ms, zone)
    ]


def _turned_on(
    db: sqlite3.Connection, period: Period, hub_boots: list[int],
) -> list[tuple[int, str]]:
    seen = [(at_ms, "hub") for at_ms in hub_boots]
    seen += [
        (row["first_ms"], row["node_id"]) for row in db.execute(
            "SELECT node_id,min(occurred_ms) AS first_ms FROM system_log GROUP BY node_id,boot"
        )
    ]
    return [
        (at_ms, f"{device} device turned_on")
        for at_ms, device in seen if at_ms >= period.start_ms + EDGE_MS
    ]


def _starts(db: sqlite3.Connection, period: Period, hub_boots: list[int]) -> list[tuple[int, str]]:
    return sorted([
        *_turned_on(db, period, hub_boots),
        *((row["occurred_ms"], f"{row['source']} {row['component']} {row['event']}")
          for row in db.execute(
              "SELECT * FROM diagnostic_record WHERE event IN ('service_started',"
              "'service_stopped','service_failed','unexpected_stop') AND occurred_ms>=?"
              " ORDER BY occurred_ms,id", (period.start_ms,),
          )),
    ], key=lambda start: start[0])


def summary(
    db: sqlite3.Connection, period: Period, zone: ZoneInfo, hub_boots: list[int],
) -> str:
    hub = installation(db)
    story = db.execute("SELECT name FROM story WHERE id=?", (hub["story_id"],)).fetchone()
    start = (period.start_ms,)
    confirmed = "confirmed" if hub["clock_confirmed"] else "not confirmed"
    counts = db.execute(
        "SELECT (SELECT count(*) FROM journey WHERE checkout_ms>=:start),"
        "(SELECT count(*) FROM playback_fact WHERE started_ms>=:start),"
        "(SELECT count(*) FROM placement_fact WHERE placed_ms>=:start)", {"start": start[0]},
    ).fetchone()
    return "".join((
        _section("Hub", [
            f"Version {__version__}",
            f"Story: {story['name'] if story else 'none'}",
            f"Exhibit: {'Open' if hub['is_open'] else 'Closed'}",
            f"Clock: {confirmed}, {stamp(period.end_ms, zone)}, {zone.key}",
            f"Tokens given out in the period: {counts[0]}. Recordings played: {counts[1]}."
            f" Tokens placed on the Mystery Object: {counts[2]}.",
        ]),
        _section("Devices", _device_lines(db, period.end_ms, zone)),
        _section("Open issues", [
            f"{stamp(row['raised_ms'], zone)} {row['kind']} ({row['key']}), {row['level']}"
            f"{', ' + row['name'] if row['name'] else ''}"
            for row in db.execute(
                "SELECT f.*,a.key,o.name FROM active_issue a JOIN issue_fact f ON f.id=a.fact_id"
                " LEFT JOIN object o ON o.id=f.object_id ORDER BY f.raised_ms"
            )
        ]),
        _section("Starts, stops and restarts", [
            f"{stamp(at_ms, zone)} {words}" for at_ms, words in _starts(db, period, hub_boots)
        ]),
        _section("Errors and warnings, most recent first", [
            f"{row['total']} x {row['level']}: {row['source']} {row['component']} {row['event']}"
            f"{' (' + row['reason'] + ')' if row['reason'] else ''},"
            f" last {stamp(row['latest'], zone)}"
            for row in db.execute(
                "SELECT source,component,event,reason,level,sum(count) AS total,"
                "max(last_ms) AS latest FROM diagnostic_record WHERE level!='Information'"
                " AND max(occurred_ms,last_ms,received_ms)>=?"
                " GROUP BY source,component,event,reason,level ORDER BY latest DESC", start,
            )
        ]),
        _section("Why recordings did not play", [
            f"{row['total']} x {row['source']}: {row['reason'] or 'no reason given'}"
            for row in db.execute(
                "SELECT source,reason,sum(count) AS total FROM diagnostic_record"
                " WHERE event='playback_refused' AND occurred_ms>=?"
                " GROUP BY source,reason ORDER BY total DESC", start,
            )
        ]),
    ))


def _reach(first: int | None, last: int | None, zone: ZoneInfo) -> str:
    if first is None:
        return "nothing recorded in the period"
    return f"{stamp(first, zone)} to {stamp(last, zone)}"


def _covered(
    db: sqlite3.Connection, table: str, column: str, device: str, period: Period, zone: ZoneInfo,
) -> str:
    first, last = db.execute(
        f"SELECT min(occurred_ms),max(occurred_ms) FROM {table} WHERE {column}=?"
        " AND max(occurred_ms,received_ms)>=?", (device, period.start_ms),
    ).fetchone()
    return _reach(first, last, zone)


def _snapshot_line(db: sqlite3.Connection, node: str, zone: ZoneInfo) -> str:
    first, last = db.execute(
        "SELECT min(received_ms),max(received_ms) FROM device_snapshot WHERE node_id=?", (node,),
    ).fetchone()
    return "never received" if last is None else (
        f"received {stamp(first, zone)}" if first == last else
        f"received {stamp(first, zone)} to {stamp(last, zone)}"
    )


def _coverage(
    db: sqlite3.Connection, period: Period, zone: ZoneInfo, hub_journal: list[int], now_ms: int,
) -> list[str]:
    journal = _reach(hub_journal[0], hub_journal[-1], zone) if hub_journal else "not collected"
    lines = [
        "hub",
        f"  diagnostics:    {_covered(db, 'diagnostic_record', 'source', 'hub', period, zone)}",
        f"  system journal: {journal}",
    ]
    for row in devices(db, now_ms, zone):
        node = str(row["id"])
        lines += [
            f"{node}: {row['state']}, last contact {row['last_contact'] or 'never'}",
            f"  diagnostics:    {_covered(db, 'diagnostic_record', 'source', node, period, zone)}",
            f"  system journal: {_covered(db, 'system_log', 'node_id', node, period, zone)}",
            f"  snapshot:       {_snapshot_line(db, node, zone)}",
        ]
    return lines


def _gaps(
    db: sqlite3.Connection, period: Period, zone: ZoneInfo, now_ms: int,
) -> list[str]:
    lines = [
        f"{row['id']} is {row['state']}. Anything it recorded after its last contact"
        f" ({row['last_contact'] or 'never'}) is still on the node."
        for row in devices(db, now_ms, zone) if row["state"] != "online" and not row["revoked"]
    ]
    places = ",".join("?" * len(LOSSES))
    lines += [
        f"{stamp(row['occurred_ms'], zone)} {row['source']}: {row['event']}"
        f" ({row['reason'] or 'no reason'}) {row['context']}"
        for row in db.execute(
            f"SELECT * FROM diagnostic_record WHERE event IN ({places})"
            " AND max(occurred_ms,received_ms)>=? ORDER BY occurred_ms,id",
            (*LOSSES, period.start_ms),
        )
    ]
    lines += [
        f"{row['source']}: {row['expected'] - row['kept']} diagnostic records are missing"
        f" between {stamp(row['first_ms'], zone)} and {stamp(row['last_ms'], zone)}."
        for row in db.execute(
            "SELECT source,max(seq)-min(seq)+1 AS expected,count(*) AS kept,"
            "min(occurred_ms) AS first_ms,max(last_ms) AS last_ms FROM diagnostic_record"
            " WHERE event!='record_unreadable' GROUP BY source,boot"
            " HAVING expected>kept AND max(received_ms)>=?", (period.start_ms,),
        )
    ]
    for table, column in (("diagnostic_record", "source"), ("system_log", "node_id")):
        lines += [
            f"{row[0]}: {row[1]} {'diagnostic records' if column == 'source' else 'journal lines'}"
            " have an estimated time, because the clock was not confirmed or the device had"
            " restarted since."
            for row in db.execute(
                f"SELECT {column},count(*) FROM {table} WHERE time_certain=0"
                f" AND max(occurred_ms,received_ms)>=? GROUP BY {column}", (period.start_ms,),
            )
        ]
    lines += [
        f"The hub’s clock changed from {stamp(jump.before_ms, zone)} to"
        f" {stamp(jump.after_ms, zone)}. Earlier entries carry the older time."
        for jump in period.jumps
    ]
    return lines


def readme(
    db: sqlite3.Connection, period: Period, zone: ZoneInfo, missing: dict[str, str],
    hub_journal: list[int], now_ms: int,
) -> str:
    return "".join((
        "echotrace support bundle\n\n"
        f"Made {stamp(now_ms, zone)} by echotrace {__version__}.\n"
        f"Covers the last 24 hours, from {stamp(period.start_ms, zone)}.\n"
        "Times use the hub’s time zone and show its offset from UTC.\n\n",
        _section("Files", FILES.rstrip().splitlines()),
        _section("What each device covers", _coverage(db, period, zone, hub_journal, now_ms)),
        _section("Known gaps", _gaps(db, period, zone, now_ms)),
        _section("Could not be collected", [f"{name}: {why}" for name, why in missing.items()]),
        _section("Good to know", [
            "In database/, dated records cover the period and every other table is complete.",
            "Passwords, login sessions, join codes and private keys are left out and shown as"
            " [removed].",
            "Audio and picture files are listed in configuration/files.csv, not copied.",
            "The same problem repeated within a minute is one entry with a count. Repeats from"
            " the last minute may not be counted yet.",
            "Nodes send their system journal about every 10 seconds and a new snapshot about"
            " every 30 minutes. They send their list of files whenever it changes.",
            "Pages that opened normally are not recorded, for staff or visitors. Pages that"
            " failed and everything staff submitted are.",
        ]),
    ))
