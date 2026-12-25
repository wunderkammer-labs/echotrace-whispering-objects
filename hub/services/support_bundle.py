import csv
import io
import json
import logging
import os
import re
import socket
import sqlite3
import subprocess
import time
from collections.abc import Callable, Iterable, Iterator
from contextlib import closing
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile
from zoneinfo import ZoneInfo

from hub import __version__, export_job
from hub.db.store import connect
from hub.services import (
    activity_view,
    device_logs,
    support_summary,
    support_tables,
    support_timeline,
    system_evidence,
)
from hub.services.record_period import Period, period
from hub.services.registry import Registry
from hub.services.support_secrets import Secrets
from hub.services.support_timeline import Timeline, stamp
from hub.services.time import DAY_MS
from hub.services.visits import installation
from shared import journal
from shared.incidents import monotonic_ms, record

FORMAT = 1
SOCKET = Path("/run/echotrace-logs/logs.sock")
COLLECT_SECONDS = 300
CERTIFICATE_SECONDS = 10
UNSAFE = re.compile(r"[^A-Za-z0-9._-]")
JOURNAL_COLUMNS = (
    "time", "received", "time_certain", "level", "unit", "program", "pid", "boot", "message",
)
DIAGNOSTIC_COLUMNS = (
    "time", "last_time", "received", "time_certain", "level", "component", "event", "outcome",
    "reason", "attempt", "count", "context", "detail", "boot", "sequence",
)
LOG = logging.getLogger(__name__)
Collector = Callable[[int, Path], None]


def ask_collector(since_ms: int, destination: Path) -> None:
    with socket.socket(socket.AF_UNIX) as client, destination.open("wb") as file:
        client.settimeout(COLLECT_SECONDS)
        client.connect(str(SOCKET))
        client.sendall(json.dumps({"since_ms": since_ms}).encode() + b"\n")
        while data := client.recv(256 * 1024):
            file.write(data)


@dataclass
class Bundle:
    root: Path
    generation: Path
    work: Path
    db: sqlite3.Connection
    archive: ZipFile
    secrets: Secrets
    period: Period
    zone: ZoneInfo
    timeline: Timeline
    missing: dict[str, str] = field(default_factory=dict)
    hub_journal: list[int] = field(default_factory=list)
    hub_boots: dict[str, int] = field(default_factory=dict)

    def attempt(self, name: str, action: Callable[[], None]) -> None:
        try:
            action()
        except Exception as error:
            LOG.exception("Part of the support bundle could not be collected: %s", name)
            self.missing[name] = self.secrets.scrub(f"{type(error).__name__}: {error}")

    def text(self, name: str, content: str) -> None:
        self.archive.writestr(name, self.secrets.scrub(content).encode("utf-8", "replace"))

    def data(self, name: str, content: object) -> None:
        self.text(name, json.dumps(content, indent=2, ensure_ascii=False, default=str) + "\n")

    def table(self, name: str, columns: Iterable[str], rows: Iterable[Iterable[object]]) -> None:
        with (
            self.archive.open(name, "w", force_zip64=True) as member,
            io.TextIOWrapper(
                member, encoding="utf-8-sig", errors="replace", newline="",
            ) as stream,
        ):
            writer = csv.writer(stream)
            writer.writerow(columns)
            for row in rows:
                writer.writerow([
                    device_logs.cell(self.secrets.scrub(value)) if isinstance(value, str)
                    else value for value in row
                ])

    def stamp(self, at_ms: int | None) -> str:
        return stamp(at_ms, self.zone)


def folder(name: str) -> str:
    return UNSAFE.sub("_", name)


def database(bundle: Bundle) -> None:
    for name in support_tables.names(bundle.db):
        bundle.attempt(f"database/{name}.csv", partial(
            bundle.table, f"database/{name}.csv", support_tables.columns(bundle.db, name),
            support_tables.rows(bundle.db, name, bundle.period.start_ms),
        ))


def logs(bundle: Bundle) -> None:
    bundle.attempt("device-log.csv", lambda: bundle.table(
        "device-log.csv", ("time", "device", "source", "level", "event", "detail"),
        ((bundle.stamp(row["occurred_ms"]), row["node_id"] or "hub", *device_logs.entry(row))
         for row in bundle.db.execute(
             "SELECT * FROM device_log WHERE occurred_ms>=? ORDER BY occurred_ms,id",
             (bundle.period.start_ms,),
         )),
    ))
    bundle.attempt("activity.csv", lambda: bundle.table(
        "activity.csv", ("time", "who", "what happened", "kind", "details"),
        ((bundle.stamp(row.occurred_ms), row.actor, row.wording, row.kind, row.details)
         for row in activity_view.entries(bundle.db, bundle.period.start_ms)),
    ))


def diagnostics(bundle: Bundle) -> None:
    def rows(source: str) -> Iterator[list[object]]:
        for row in bundle.db.execute(
            "SELECT * FROM diagnostic_record WHERE source=?"
            " AND max(occurred_ms,last_ms,received_ms)>=? ORDER BY occurred_ms,id",
            (source, bundle.period.start_ms),
        ):
            yield [
                bundle.stamp(row["occurred_ms"]), bundle.stamp(row["last_ms"]),
                bundle.stamp(row["received_ms"]), "yes" if row["time_certain"] else "no",
                *(row[key] for key in DIAGNOSTIC_COLUMNS[4:-2]), row["boot"], row["seq"],
            ]

    sources = {"hub", *support_summary.nodes(bundle.db), *(
        row[0] for row in bundle.db.execute("SELECT DISTINCT source FROM diagnostic_record")
    )}
    for source in sorted(sources):
        name = f"diagnostics/{folder(source)}.csv"
        bundle.attempt(name, partial(bundle.table, name, DIAGNOSTIC_COLUMNS, rows(source)))


def node_system(bundle: Bundle) -> None:
    def lines(node: str) -> Iterator[list[object]]:
        for row in bundle.db.execute(
            "SELECT * FROM system_log WHERE node_id=? AND max(occurred_ms,received_ms)>=?"
            " ORDER BY occurred_ms,id", (node, bundle.period.start_ms),
        ):
            yield [
                bundle.stamp(row["occurred_ms"]), bundle.stamp(row["received_ms"]),
                "yes" if row["time_certain"] else "no",
                support_timeline.journal_level(row["priority"]), row["unit"], row["identifier"],
                row["pid"], row["boot"], row["message"],
            ]

    def snapshot(node: str) -> None:
        for name, collected_ms, content, whole in system_evidence.sections(bundle.db, node):
            note = "" if whole else "[Only part of this section has reached the hub.]\n"
            bundle.text(
                f"system/{folder(node)}/{folder(name)}.txt",
                f"Collected {bundle.stamp(collected_ms)} by the clock on {node}\n{note}\n{content}",
            )

    for node in support_summary.nodes(bundle.db):
        home = f"system/{folder(node)}"
        name = f"{home}/journal.csv"
        bundle.attempt(name, partial(bundle.table, name, JOURNAL_COLUMNS, lines(node)))
        bundle.attempt(f"{home}/", partial(snapshot, node))


def _collected_text(bundle: Bundle, collected: ZipFile, name: str, target: str) -> None:
    content = io.StringIO(collected.read(name).decode("utf-8", "replace"))
    bundle.text(target, "".join(bundle.secrets.lines(content)))


def _hub_lines(collected: ZipFile) -> Iterator[bytes]:
    with collected.open("journal.jsonl") as stream:
        yield from stream


def _hub_journal(bundle: Bundle, collected: ZipFile) -> None:
    def every_field() -> None:
        with bundle.archive.open(
            "system/hub/journal-every-field.jsonl", "w", force_zip64=True,
        ) as member:
            for raw in _hub_lines(collected):
                row = {
                    key: bundle.secrets.scrub(value)
                    for key, value in journal.readable(journal.entry(raw)).items()
                }
                member.write(json.dumps(row, ensure_ascii=False).encode("utf-8", "replace") + b"\n")

    def rows() -> Iterator[list[object]]:
        for raw in _hub_lines(collected):
            line = journal.parse(raw)
            bundle.hub_boots.setdefault(line.boot, line.wall_ms)
            bundle.hub_journal.append(line.wall_ms)
            del bundle.hub_journal[1:-1]
            yield [
                bundle.stamp(line.wall_ms), "", "", support_timeline.journal_level(line.priority),
                line.unit, line.identifier, line.pid, line.boot, line.message,
            ]

    bundle.attempt("system/hub/journal.csv", lambda: bundle.table(
        "system/hub/journal.csv", JOURNAL_COLUMNS, rows(),
    ))
    bundle.attempt("system/hub/journal-every-field.jsonl", every_field)
    bundle.attempt("timeline.csv: hub system journal", lambda: bundle.timeline.add(
        support_timeline.journal_event("hub", journal.parse(raw)) for raw in _hub_lines(collected)
    ))


def hub_system(bundle: Bundle, collector: Collector) -> None:
    file = bundle.work / "collected.zip"
    collector(bundle.period.start_ms, file)
    try:
        opened = ZipFile(file)
    except BadZipFile as error:
        raise OSError("The hub’s system logs did not arrive completely.") from error
    with opened as collected:
        for name, problem in json.loads(collected.read("missing.json")).items():
            bundle.missing[f"system/hub: {name}"] = problem
        if "journal.jsonl" in collected.namelist():
            _hub_journal(bundle, collected)
        for name in collected.namelist():
            if name in ("journal.jsonl", "missing.json"):
                continue
            home, _, rest = name.partition("/")
            target = f"configuration/hub/{rest}" if home == "configuration" else (
                f"system/hub/{rest}"
            )
            bundle.attempt(target, partial(_collected_text, bundle, collected, name, target))


def _downloaded(db: sqlite3.Connection, node: str) -> dict[str, str] | None:
    for name, _, content, _ in system_evidence.sections(db, node):
        if name == "content-files":
            return dict(
                parts for line in content.splitlines()[1:] if len(parts := line.split()) == 2
            )
    return None


def content_files(bundle: Bundle) -> None:
    nodes = support_summary.nodes(bundle.db)
    held = {node: _downloaded(bundle.db, node) for node in nodes}
    known = {row["digest"]: row for row in bundle.db.execute("SELECT * FROM asset")}
    folder_ = bundle.generation / "assets"
    stored = {path.name: path for path in folder_.rglob("*") if path.is_file()}
    uses: dict[str, list[str]] = {}
    for query in (
        "SELECT audio_digest,'audio',id FROM content_revision",
        "SELECT murmur_digest,'murmur',id FROM content_revision",
        "SELECT transcript_digest,'transcript',id FROM content_revision",
        "SELECT asset_digest,'picture',object_id FROM object_picture",
        "SELECT phone_digest,'phone picture',object_id FROM object_picture",
        "SELECT logo_digest,'logo','' FROM installation",
    ):
        for digest, use, owner in bundle.db.execute(query):
            if digest:
                uses.setdefault(digest, []).append(f"{use} {owner}".strip())

    def rows() -> Iterator[list[object]]:
        for digest in sorted({*known, *stored, *uses}):
            row, path = known.get(digest), stored.get(digest)
            yield [
                digest, row["media_type"] if row else "", row["size_bytes"] if row else "",
                bundle.stamp(row["created_ms"]) if row else "", "; ".join(uses.get(digest, [])),
                path.stat().st_size if path else "missing",
                *("unknown" if files is None else files.get(digest, "no")
                  for files in held.values()),
            ]

    bundle.table(
        "configuration/files.csv",
        ("sha256", "type", "size_bytes", "saved", "used_for", "size_on_hub",
         *(f"size_on_{node}" for node in nodes)),
        rows(),
    )


def node_settings(bundle: Bundle) -> None:
    registry = Registry(bundle.db, "")
    is_open = bool(installation(bundle.db)["is_open"])
    for node in support_summary.nodes(bundle.db):
        name = f"configuration/{folder(node)}/settings-sent.json"
        bundle.attempt(name, partial(bundle.data, name, registry.snapshot(node, is_open)))


def certificates(bundle: Bundle) -> None:
    parts = []
    for path in sorted((bundle.root / "transport").rglob("*.pem")):
        result = subprocess.run(
            ["openssl", "x509", "-noout", "-subject", "-issuer", "-serial", "-dates",
             "-fingerprint", "-sha256", "-in", str(path)],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False,
            timeout=CERTIFICATE_SECONDS,
        )
        shown = result.stdout if result.returncode == 0 else "[not a readable certificate]\n"
        parts.append(f"# {path}\n{shown}")
    bundle.text("configuration/hub/certificates.txt", "\n".join(parts) or "[none found]\n")


def stored_files(bundle: Bundle) -> None:
    def rows() -> Iterator[list[object]]:
        for home, folders, files in os.walk(bundle.root):
            folders[:] = [name for name in folders if name not in ("assets", "runtime")]
            for name in sorted(files):
                path = Path(home) / name
                try:
                    found = path.lstat()
                except OSError:
                    continue
                yield [
                    str(path.relative_to(bundle.root)), found.st_size,
                    bundle.stamp(int(found.st_mtime * 1000)), oct(found.st_mode & 0o7777),
                    found.st_uid, found.st_gid,
                ]

    bundle.table(
        "configuration/hub/stored-files.csv",
        ("file", "bytes", "changed", "permissions", "owner", "group"), rows(),
    )
    for path in sorted(bundle.root.glob("*.json")):
        bundle.text(f"configuration/hub/state/{path.name}", path.read_text(errors="replace"))


def versions(bundle: Bundle) -> None:
    bundle.data("configuration/versions.json", {
        "hub": __version__,
        "database_schema": [
            row[0] for row in bundle.db.execute("SELECT version FROM schema_migration")
        ],
        "sqlite": sqlite3.sqlite_version,
        "nodes": [dict(row) for row in bundle.db.execute(
            "SELECT n.id,n.role,n.expected_release,n.revoked,s.release,s.protocol"
            " FROM node n LEFT JOIN node_state s ON s.node_id=n.id ORDER BY n.id"
        )],
    })


def add_timeline(bundle: Bundle) -> None:
    for name, read in support_timeline.SOURCES.items():
        bundle.attempt(
            f"timeline.csv: {name}", partial(bundle.timeline.add, read(bundle.db, bundle.period)),
        )


def write_timeline(bundle: Bundle) -> None:
    bundle.table(
        "timeline.csv", ("time", "received", *support_timeline.COLUMNS[2:]),
        bundle.timeline.rows(bundle.zone),
    )


def create(
    generation: Path, destination: Path, now_ms: int, collector: Collector = ask_collector,
) -> None:
    began = monotonic_ms()
    root = generation.parents[1]
    with TemporaryDirectory(dir=destination.parent) as folder_:
        work = Path(folder_)
        copy = work / "hub.db"
        export_job.snapshot(generation / "hub.db", copy)
        with (
            closing(connect(copy)) as db, closing(Timeline(work / "timeline.db")) as timeline,
            ZipFile(destination, "w", compression=ZIP_DEFLATED) as archive,
        ):
            zone = ZoneInfo(installation(db)["timezone"])
            bundle = Bundle(
                root, generation, work, db, archive, Secrets.of(db), period(db, now_ms, DAY_MS),
                zone, timeline,
            )
            for name, part in (
                ("database/", lambda: database(bundle)),
                ("logs", lambda: logs(bundle)),
                ("diagnostics/", lambda: diagnostics(bundle)),
                ("system/", lambda: node_system(bundle)),
                ("system/hub/", lambda: hub_system(bundle, collector)),
                ("configuration/files.csv", lambda: content_files(bundle)),
                ("configuration/", lambda: node_settings(bundle)),
                ("configuration/hub/certificates.txt", lambda: certificates(bundle)),
                ("configuration/hub/stored-files.csv", lambda: stored_files(bundle)),
                ("configuration/versions.json", lambda: versions(bundle)),
                ("timeline.csv", lambda: add_timeline(bundle)),
                ("timeline.csv", lambda: write_timeline(bundle)),
                ("summary.txt", lambda: bundle.text(
                    "summary.txt", support_summary.summary(
                        db, bundle.period, zone, list(bundle.hub_boots.values()),
                    ),
                )),
                ("system.json", lambda: bundle.data("system.json", {
                    "bundle_format": FORMAT, "made": bundle.stamp(now_ms), "time_zone": zone.key,
                    "period_from": bundle.stamp(bundle.period.start_ms),
                    "period_to": bundle.stamp(now_ms), "hub_version": __version__,
                    "installation": dict(installation(db)),
                    "nodes": support_summary.devices(db, now_ms, zone),
                })),
            ):
                bundle.attempt(name, part)
            bundle.text("README.txt", support_summary.readme(
                db, bundle.period, zone, bundle.missing, bundle.hub_journal, now_ms,
            ))
    record(
        "support", "bundle_made", "ok", took_ms=monotonic_ms() - began,
        bytes=destination.stat().st_size, missing=len(bundle.missing),
    )


def settled(generation: Path, destination: Path, now_ms: int, wait_seconds: float = 4) -> None:
    time.sleep(wait_seconds)
    create(generation, destination, now_ms + int(wait_seconds * 1000))
