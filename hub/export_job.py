import argparse
import fcntl
import hashlib
import json
import math
import os
import resource
import signal
import sqlite3
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import closing, contextmanager, nullcontext
from dataclasses import dataclass
from pathlib import Path

from shared.incidents import record

WALL_SECONDS = 180
CPU_SECONDS = 150
OUTPUT_BYTES = 64 * 1024 * 1024
RSS_MIB = 256
SNAPSHOT_SECONDS = 10
REQUIRED_PHRASES = (
    "Exhibit report", "Journeys over time", "Busiest times", "The Mystery Object",
    "Objects", "Reliability", "Journeys", "About these figures",
    "Median journey", "Typical listening time", "Every figure is anonymous",
)
FORBIDDEN_PHRASES: tuple[str, ...] = ()


class ExportBusy(RuntimeError):
    pass


class ExportFailed(RuntimeError):
    pass


@dataclass(frozen=True, kw_only=True)
class ExportRequest:
    db_path: Path
    story_id: str
    out: Path
    exported_ms: int
    window_from: int = 0
    window_to: int = 4_102_444_800_000
    page_size: str | None = None
    wall_seconds: float = WALL_SECONDS
    logo: Path | None = None
    selection: Path | None = None


@dataclass
class ExportResult:
    path: Path
    digest: str
    size: int
    seconds: float


def _peak_rss_bytes() -> int:
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform == "darwin":
        return peak
    return peak * 1024


def _watch_memory() -> None:
    limit = RSS_MIB * 1024 * 1024
    while True:
        time.sleep(0.2)
        if _peak_rss_bytes() > limit:
            os.kill(os.getpid(), signal.SIGKILL)


def _apply_limits() -> None:
    resource.setrlimit(resource.RLIMIT_FSIZE, (OUTPUT_BYTES, OUTPUT_BYTES))
    resource.setrlimit(resource.RLIMIT_CPU, (CPU_SECONDS, CPU_SECONDS))


def _render(args: argparse.Namespace) -> dict[str, bytes]:
    from hub.db.store import connect
    from hub.services import report_csv, report_pdf
    from hub.services.report_selection import export_selection
    from hub.services.reports import Projection

    with closing(connect(Path(args.db), readonly=True)) as db:
        db.execute("BEGIN")
        saved = json.loads(Path(args.selection).read_text()) if args.selection else {}
        projection = Projection(
            db, args.story, args.window_from, args.window_to, tuple(saved.get("languages", ())),
            as_of_ms=args.exported if saved else None,
        )
        selection = (
            export_selection(db, projection, saved) if args.kind == "pdf" and saved else None
        )
    outputs = {}
    if args.kind in ("pdf", "pair"):
        path = Path(args.logo) if args.logo else None
        data = report_pdf.render(
            projection, args.page_size or "letter", args.exported, path, selection=selection,
        )
        required: tuple[str, ...] = REQUIRED_PHRASES
        if selection is not None and selection.today:
            required = tuple(phrase for phrase in required if phrase != "Busiest times")
        report_pdf.validate(
            data, args.page_size or "letter", required, FORBIDDEN_PHRASES
        )
        outputs["pdf"] = data
    if args.kind in ("csv", "pair"):
        outputs["csv"] = report_csv.build_projection(projection, args.exported)
    return outputs


def _child_main(args: argparse.Namespace) -> int:
    _apply_limits()
    signal.alarm(math.ceil(args.wall_seconds))
    threading.Thread(target=_watch_memory, daemon=True).start()
    started = time.monotonic()
    content = _render(args)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    result = {}
    suffixes = {"pdf": "report.pdf", "csv": "data.zip"}
    for kind, data in content.items():
        if len(data) > OUTPUT_BYTES:
            raise ExportFailed("the export exceeds its output limit")
        path = out / f"{args.story}-{suffixes[kind]}"
        path.write_bytes(data)
        result[kind] = {
            "name": path.name,
            "digest": hashlib.sha256(data).hexdigest(),
            "size": len(data),
            "seconds": round(time.monotonic() - started, 3),
        }
    print(json.dumps(result))
    return 0


@contextmanager
def export_slot(directory: Path) -> Iterator[int]:
    with (directory / ".export.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ExportBusy("another export is already running") from error
        yield lock.fileno()


def snapshot(db_path: Path, destination: Path) -> None:
    from hub.db.store import connect

    deadline = time.monotonic() + SNAPSHOT_SECONDS

    def check_deadline(_status: int, _remaining: int, _pages: int) -> None:
        if time.monotonic() > deadline:
            raise ExportFailed("the report snapshot ran out of time")

    with closing(connect(db_path, readonly=True)) as source:
        with closing(sqlite3.connect(destination)) as saved:
            source.backup(saved, pages=256, progress=check_deadline)


def run(kind: str, request: ExportRequest, *, slot: int | None = None) -> ExportResult:
    with nullcontext(slot) if slot is not None else export_slot(request.db_path.parent) as held:
        return _run(kind, request, slot=held)[kind]


def run_pair(
    request: ExportRequest, *, slot: int | None = None,
) -> tuple[ExportResult, ExportResult]:
    with nullcontext(slot) if slot is not None else export_slot(request.db_path.parent) as held:
        result = _run("pair", request, slot=held)
    return result["pdf"], result["csv"]


def _run(kind: str, request: ExportRequest, *, slot: int) -> dict[str, ExportResult]:
    command = [
        sys.executable,
        "-m",
        "hub.export_job",
        "--kind",
        kind,
        "--db",
        str(request.db_path),
        "--story",
        request.story_id,
        "--out",
        str(request.out),
        "--exported",
        str(request.exported_ms),
        "--window-from",
        str(request.window_from),
        "--window-to",
        str(request.window_to),
        "--wall-seconds",
        str(request.wall_seconds),
    ]
    if request.page_size:
        command += ["--page-size", request.page_size]
    if request.logo is not None:
        command += ["--logo", str(request.logo)]
    if request.selection is not None:
        command += ["--selection", str(request.selection)]
    with subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, pass_fds=(slot,)
    ) as process:
        try:
            stdout, stderr = process.communicate(timeout=request.wall_seconds)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            raise ExportFailed("the export ran out of time")
    if process.returncode != 0:
        output = stderr.decode(errors="replace").strip()
        record("reports", "export_stopped", "failed", detail=output, code=process.returncode)
        tail = output.splitlines()
        raise ExportFailed(f"the export failed: {tail[-1] if tail else 'no output'}")
    try:
        results = {
            output_kind: ExportResult(
                path=request.out / result["name"], digest=result["digest"],
                size=result["size"], seconds=result["seconds"],
            )
            for output_kind, result in json.loads(stdout).items()
        }
        expected = {"pdf", "csv"} if kind == "pair" else {kind}
        if results.keys() != expected:
            raise ExportFailed("the export did not produce all requested files")
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise ExportFailed("the export returned an invalid result") from error
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--kind", choices=["pdf", "csv", "pair"], required=True)
    parser.add_argument("--db", required=True)
    parser.add_argument("--story", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--exported", type=int, required=True)
    parser.add_argument("--window-from", type=int, default=0)
    parser.add_argument("--window-to", type=int, default=4_102_444_800_000)
    parser.add_argument("--page-size")
    parser.add_argument("--logo")
    parser.add_argument("--selection")
    parser.add_argument("--wall-seconds", type=float, default=WALL_SECONDS)
    args = parser.parse_args(argv)
    return _child_main(args)


if __name__ == "__main__":
    raise SystemExit(main())
