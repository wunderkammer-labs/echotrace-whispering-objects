import json
import logging
import shutil
import sqlite3
import tempfile
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import uuid4

from hub import export_job
from hub.db.store import connect, mutation
from hub.services.activity import log_activity
from hub.services.assets import asset_path, record_asset, sha256_file, write_asset
from hub.services.generation import Generations
from hub.services.report_resources import LOGO_MAX_BYTES
from hub.services.staging import collect_released, discard_story_stages, release_asset
from hub.services.story import NAME_BLANK, StoryError, require, revision
from hub.services.time import Moment
from hub.services.visits import installation, previous_operation, remember_operation

EXHIBIT_OPEN = "Close the exhibit to start a new story."
REPORT_FAILED = (
    "The final report couldn’t be prepared. The story wasn’t retired. Try again."
)
STORY_CHANGED = (
    "The story changed while the report was prepared. Nothing was retired. "
    "Try again once the changes are saved."
)
ASSET_LIMIT = 64 * 1024 * 1024
PDF_MEDIA = "application/pdf"
CSV_MEDIA = "application/zip"
ADMINISTRATOR_REQUIRED = "Only administrators can start a new story."
REPORT_SETTINGS = ("gate_rev", "recovery_id", "paper", "logo_digest", "timezone", "report_revision")
logger = logging.getLogger(__name__)


class RetirementError(StoryError):
    pass


def completed_archive(db: sqlite3.Connection, operation: str, actor_id: str) -> str:
    row = db.execute(
        "SELECT e.name FROM staff_operation o JOIN earlier_story e"
        " ON e.id=CASE WHEN json_valid(o.result) THEN json_extract(o.result,'$.archive') END"
        " WHERE o.id=? AND o.kind='story_retire'"
        " AND CASE WHEN json_valid(o.result) THEN json_extract(o.result,'$.actor') END=?",
        (operation, actor_id),
    ).fetchone()
    return str(row["name"]) if row is not None else ""


@contextmanager
def _work_directory(db_path: Path) -> Iterator[tuple[Path, int]]:
    root = db_path.parent
    with export_job.export_slot(db_path.parents[2]) as slot:
        workspace = root / ".retirement-work"
        workspace.mkdir(mode=0o700, exist_ok=True)
        for abandoned in workspace.iterdir():
            if abandoned.name.startswith("export-") and abandoned.is_dir():
                shutil.rmtree(abandoned)
        with tempfile.TemporaryDirectory(prefix="export-", dir=workspace) as work:
            yield Path(work), slot


def _check_administrator(db: sqlite3.Connection, actor_id: str) -> None:
    allowed = db.execute(
        "SELECT 1 FROM staff_account WHERE id=? AND active=1"
        " AND role='administrator' AND temporary_password=0",
        (actor_id,),
    ).fetchone()
    if allowed is None:
        raise RetirementError(ADMINISTRATOR_REQUIRED)


def _check_story(
    db: sqlite3.Connection, actor_id: str, story_id: str, story_revision: int | None
) -> sqlite3.Row:
    _check_administrator(db, actor_id)
    state = installation(db)
    if state["is_open"]:
        raise RetirementError(EXHIBIT_OPEN)
    if state["story_id"] != story_id or story_revision != revision(db, story_id):
        raise RetirementError(STORY_CHANGED)
    return state


def _story_asset_digests(db: sqlite3.Connection, story_id: str) -> list[str]:
    digests: list[str] = []
    for row in db.execute(
        "SELECT audio_digest,transcript_digest,murmur_digest FROM content_revision"
        " WHERE story_id=?",
        (story_id,),
    ):
        digests += [row["audio_digest"], row["transcript_digest"], row["murmur_digest"]]
    for row in db.execute(
        "SELECT asset_digest,phone_digest FROM object_picture WHERE object_id IN"
        " (SELECT id FROM object WHERE story_id=?)",
        (story_id,),
    ):
        digests += [row["asset_digest"], row["phone_digest"]]
    return [digest for digest in digests if digest]


def _clear_story_rows(db: sqlite3.Connection, story_id: str) -> None:
    objects = "SELECT id FROM object WHERE story_id=?"
    db.execute("DELETE FROM journey WHERE story_id=?", (story_id,))
    db.execute(
        "DELETE FROM playback_fact WHERE object_id IN (" + objects + ")", (story_id,)
    )
    db.execute(
        "DELETE FROM active_issue WHERE fact_id IN"
        " (SELECT id FROM issue_fact WHERE story_id=?)",
        (story_id,),
    )
    db.execute("DELETE FROM issue_fact WHERE story_id=?", (story_id,))
    for table in ("staff_test", "object_check", "pending_tag", "pairing_attempt"):
        db.execute(f"DELETE FROM {table} WHERE object_id IN (" + objects + ")", (story_id,))
    db.execute(
        "UPDATE token SET last_seen_object_id=NULL WHERE last_seen_object_id IN"
        " (" + objects + ")",
        (story_id,),
    )
    db.execute(
        "DELETE FROM card_language_copy WHERE language_id IN"
        " (SELECT id FROM language WHERE story_id=?)",
        (story_id,),
    )
    db.execute(
        "INSERT OR IGNORE INTO retired_link (public_id)"
        " SELECT public_id FROM object WHERE story_id=?",
        (story_id,),
    )
    db.execute("DELETE FROM object WHERE story_id=?", (story_id,))
    db.execute("DELETE FROM story WHERE id=?", (story_id,))


def _clear_story_traces(db: sqlite3.Connection, story_id: str) -> None:
    db.execute(
        "DELETE FROM staff_operation WHERE result=? OR result IN"
        " (SELECT id FROM object WHERE story_id=? UNION SELECT id FROM language WHERE story_id=?"
        " UNION SELECT id FROM journey WHERE story_id=?"
        " UNION SELECT id FROM exhibit_session WHERE story_id=?)"
        " OR kind IN ('open','close','checkout','checkin','lost') OR kind GLOB 'language_*'",
        (story_id, story_id, story_id, story_id, story_id),
    )
    db.execute(
        "UPDATE activity_log SET details='{}'"
        " WHERE kind GLOB 'object_*' OR kind GLOB 'language_*'"
        " OR kind GLOB 'story_*' OR kind IN"
        " ('token_checked_out','token_checked_in','token_marked_lost')"
    )
    clear_log_details(db)


def clear_log_details(db: sqlite3.Connection) -> None:
    for table, column in (
        ("activity_log", "details"), ("device_log", "details"), ("diagnostic_record", "context"),
    ):
        db.execute(
            f"UPDATE {table} SET {column}=CASE WHEN json_valid({column}) THEN"
            f" json_remove({column},'$.story','$.story_id','$.story_name',"
            " '$.object','$.object_id','$.object_name','$.location',"
            " '$.language','$.language_id','$.language_name',"
            " '$.journey','$.journey_id','$.visit','$.visit_id') ELSE '{}' END"
        )


def retire(
    db: sqlite3.Connection,
    *,
    db_path: Path,
    assets_root: Path,
    story_id: str,
    story_revision: int | None,
    name: str,
    operation: str,
    actor_id: str,
    now: Moment,
) -> str:
    cleaned = name.strip()
    if not cleaned:
        raise StoryError(NAME_BLANK)
    if not operation:
        raise RetirementError(STORY_CHANGED)
    body = (actor_id, story_id, story_revision, cleaned)
    generations = Generations(db_path.parents[2])
    try:
        with generations.maintenance(shared=True), _work_directory(db_path) as (work, slot):
            if generations.journal.exists() or generations.selected() != db_path.parent.name:
                raise RetirementError(STORY_CHANGED)
            _check_administrator(db, actor_id)
            remembered = previous_operation(db, operation, "story_retire", body)
            if remembered is not None:
                archived = completed_archive(db, operation, actor_id)
                if not archived:
                    raise RetirementError(STORY_CHANGED)
                return archived
            _check_story(db, actor_id, story_id, story_revision)
            snapshot = work / "snapshot.db"
            export_job.snapshot(db_path, snapshot)
            with closing(connect(snapshot, readonly=True)) as saved:
                original = _check_story(saved, actor_id, story_id, story_revision)
                story = require(saved)
            start = story["live_since_ms"]
            page_size = str(original["paper"] or "Letter").lower()
            window = (int(start), now.wall_ms) if start is not None else (1, 0)
            logo = None
            if original["logo_digest"]:
                source = asset_path(assets_root, str(original["logo_digest"]))
                if source.stat().st_size > LOGO_MAX_BYTES:
                    raise export_job.ExportFailed("the museum logo exceeds the export limit")
                logo = work / "museum-logo"
                shutil.copyfile(source, logo)
                if sha256_file(logo) != original["logo_digest"]:
                    raise export_job.ExportFailed("the museum logo differs from its stored digest")
            pdf, csv = export_job.run_pair(
                export_job.ExportRequest(
                    db_path=snapshot, story_id=story_id, out=work, exported_ms=now.wall_ms,
                    window_from=window[0], window_to=window[1], page_size=page_size, logo=logo,
                ),
                slot=slot,
            )
            with mutation(db):
                state = _check_story(db, actor_id, story_id, story_revision)
                if any(state[key] != original[key] for key in REPORT_SETTINGS):
                    raise RetirementError(STORY_CHANGED)
                _finish(db, assets_root, story, cleaned, operation, body, actor_id, now, pdf, csv)
    except RetirementError:
        raise
    except ValueError as error:
        raise RetirementError(STORY_CHANGED) from error
    except (export_job.ExportFailed, export_job.ExportBusy, OSError) as error:
        raise RetirementError(REPORT_FAILED) from error
    try:
        collect_released(db, assets_root)
    except (OSError, sqlite3.Error):
        logger.exception("Archive saved. Deferred released asset cleanup.")
    return str(story["name"])


def _finish(
    db: sqlite3.Connection,
    assets_root: Path,
    story: sqlite3.Row,
    cleaned: str,
    operation: str,
    body: tuple[object, ...],
    actor_id: str,
    now: Moment,
    pdf: export_job.ExportResult,
    csv: export_job.ExportResult,
) -> None:
    archived = []
    for export, media in ((pdf, PDF_MEDIA), (csv, CSV_MEDIA)):
        with export.path.open("rb") as source:
            digest, size = write_asset(assets_root, source, ASSET_LIMIT)
        if (digest, size) != (export.digest, export.size):
            raise export_job.ExportFailed("stored archive did not match the validated export")
        record_asset(db, digest, size, media, now.wall_ms)
        archived.append(digest)
    earlier_id = str(uuid4())
    db.execute(
        "INSERT INTO earlier_story(id,name,live_since_ms,retired_ms,pdf_digest,csv_digest)"
        " VALUES (?,?,?,?,?,?)",
        (earlier_id, story["name"], story["live_since_ms"], now.wall_ms, *archived),
    )
    new_id = str(uuid4())
    db.execute("INSERT INTO story(id,name) VALUES (?,?)", (new_id, cleaned))
    db.execute(
        "UPDATE installation SET story_id=?,content_epoch=content_epoch+1,"
        " gate_rev=gate_rev+1,eligibility_epoch=eligibility_epoch+1,recovery_id=? WHERE id=1",
        (new_id, str(uuid4())),
    )
    old_id = str(story["id"])
    digests = _story_asset_digests(db, old_id)
    _clear_story_traces(db, old_id)
    discard_story_stages(db)
    _clear_story_rows(db, old_id)
    db.execute("DELETE FROM node_state")
    db.execute("DELETE FROM publish_outbox")
    db.execute("DELETE FROM ingest_receipt")
    for digest in digests:
        release_asset(db, assets_root, digest)
    log_activity(
        db, now.wall_ms, "story_retired",
        {"story": str(story["id"]), "name": story["name"]}, actor_id=actor_id,
    )
    receipt = json.dumps({"archive": earlier_id, "actor": actor_id}, separators=(",", ":"))
    remember_operation(db, operation, "story_retire", body, receipt, now)
