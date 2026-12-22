import csv
import io
import sqlite3
import zipfile
from unicodedata import normalize

from hub.services.reports import Projection

SUMMARY_COLUMNS = [
    "story name",
    "dates from",
    "dates to",
    "languages",
    "journeys",
    "finished",
    "did not finish",
    "in progress",
    "completion rate",
    "typical listening time (minutes)",
    "median whispers heard",
    "whispers in the story",
    "placed a token",
    "conclusion first time",
    "conclusion after a prompt",
    "prompted and did not come back",
    "no prompt or conclusion",
    "issues raised",
    "exported at",
]
DAILY_COLUMNS = ["date", "language", "journeys", "finished", "did not finish", "in progress"]
OBJECTS_COLUMNS = [
    "object name",
    "location",
    "language",
    "journeys",
    "heard by (count and share)",
    "came near (count)",
    "stopped to listen (count and share)",
    "listened through (count and share)",
    "usually heard next",
    "missing when prompted (count and share)",
    "last heard by journeys that did not finish (count and share)",
    "playbacks",
    "playbacks with a wait",
    "overlooked",
    "often a wait",
    "had problems",
    "unavailable while open (minutes)",
    "whisper updated within the dates",
]
JOURNEYS_COLUMNS = [
    "journey number",
    "date",
    "start time",
    "visit length (minutes)",
    "language",
    "result",
    "finished at",
    "objects heard in order",
    "times between them (minutes)",
    "prompts received",
    "placements at the Mystery Object",
]
ISSUES_COLUMNS = [
    "raised at",
    "resolved at",
    "object",
    "kind",
    "level",
    "report wording",
]

README = """echotrace CSV data

This archive holds the whole exhibit data for one story export. The dates and
languages chosen on the Reports page apply; the table filters and searches do
not. Every file holds the full set for the dates and languages named in
summary.csv. Every row that belongs to a language carries
its language. All data is anonymous: a journey is one visit by one token, and
no file holds a token number, a beacon or NFC identifier, or any personal
information.

summary.csv: one row for the export. It names the story, the dates from and to,
the languages, the journey counts, the completion rate (finished journeys as a
share of journeys that are no longer in progress), the typical listening time
(the median first-whisper to first-conclusion interval over finished journeys
with a first whisper), the median whispers heard per journey, the number of
whispers in the story, the Mystery Object outcome counts over journeys that
have ended, the issues raised in the dates, and the time of export. No prompt
or conclusion includes visits with no placement and visits with only silent
placements.

daily.csv: one row per day and language: journeys started, finished, did not
finish and in progress.

objects.csv: one row per whispering object and language. heard by is journeys
that heard the whisper at least once over all journeys in the language. came
near is journeys whose token entered the object’s Notice zone. stopped to
listen is journeys whose token reached the Listen zone over journeys that came
near. listened through is journeys that heard the whisper over journeys with a
playback. usually heard next is the whisper most often heard next. missing
when prompted is journeys prompted at the Mystery Object whose token lacked
the whisper, over journeys that were prompted. last heard by journeys that did
not finish is journeys that did not finish whose last whisper heard was this
one. playbacks counts playbacks of the whisper and playbacks with a wait.
overlooked is yes when heard by, stopped to listen or listened through is
below 50 percent, not enough journeys when fewer than 20 journeys came near,
and no otherwise. often a wait is yes when more than half of the playbacks had
a token arriving partway through. had problems is yes when the object had a
Fix now issue of not responding or a missing file in the dates. unavailable
while open is minutes the object could not be heard while the exhibit was
open. whisper updated within the dates is the most recent day in the date range
when the object was added or its recorded whisper changed, or blank.

journeys.csv: one row per journey, in checkout order. The journey number is an
anonymous sequence for this export only. visit length runs from check-out to
the first conclusion playback start, or to the end of an unfinished visit, and
is empty when the length is unknown, such as a visit interrupted by restore.
objects heard in order lists the whispers heard, in order; times between them
gives the minutes between each pair; prompts received names the prompts from
the Mystery Object; placements lists each Mystery Object outcome.

issues.csv: one row per issue raised in the dates: raised and resolved times,
the object (or "Token" for a token issue, without its number), the issue kind,
its level and its report wording. No file holds the raw diagnostic text.

Cells that could be read as formulas carry a leading apostrophe so spreadsheets
treat them as text. Empty cells mean the figure is not available for that row.
"""


def _safe(value: str) -> str:
    stripped = normalize("NFKC", value).lstrip()
    if value.startswith(("\t", "\r", "\n")) or stripped[:1] in ("=", "+", "-", "@"):
        return "'" + value
    return value


def _csv(columns: list[str], rows: list[list[str]]) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(columns)
    for row in rows:
        writer.writerow([_safe(cell) for cell in row])
    return buffer.getvalue()


def build(
    db: sqlite3.Connection, story_id: str, from_ms: int, to_ms: int, exported_ms: int
) -> bytes:
    return build_projection(Projection(db, story_id, from_ms, to_ms), exported_ms)


def build_projection(projection: Projection, exported_ms: int) -> bytes:
    never_opened = projection.from_ms > projection.to_ms
    tables = (
        (
            "summary.csv",
            SUMMARY_COLUMNS,
            [] if never_opened else [projection.summary_row(exported_ms)],
        ),
        ("daily.csv", DAILY_COLUMNS, [] if never_opened else projection.daily_rows()),
        ("objects.csv", OBJECTS_COLUMNS, [] if never_opened else projection.object_rows()),
        ("journeys.csv", JOURNEYS_COLUMNS, [] if never_opened else projection.journey_rows()),
        ("issues.csv", ISSUES_COLUMNS, [] if never_opened else projection.issue_rows()),
    )
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as package:
        for name, columns, rows in tables:
            package.writestr(name, "\ufeff" + _csv(columns, rows))
        if never_opened:
            scope = "\nThis story never opened.\n"
        else:
            summary = tables[0][2][0]
            scope = (
                f"\nDates: {summary[1]} to {summary[2]}. "
                f"Languages: {summary[3] or 'No journeys recorded'}.\n"
            )
        package.writestr("README.txt", README + scope)
    data = archive.getvalue()
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        expected_files = [table[0] for table in tables] + ["README.txt"]
        if package.namelist() != expected_files:
            raise ValueError("The data archive contains unexpected files")
        for name, columns, rows in tables:
            with package.open(name) as member:
                reader = csv.reader(io.TextIOWrapper(member, "utf-8-sig", newline=""), strict=True)
                if next(reader, None) != columns:
                    raise ValueError("The data archive has unexpected columns")
                count = 0
                for row in reader:
                    count += 1
                    if len(row) != len(columns) or any(_safe(cell) != cell for cell in row):
                        raise ValueError("The data archive contains an invalid row")
                if count != len(rows):
                    raise ValueError("The data archive has an unexpected row count")
        package.read("README.txt").decode("utf-8")
    return data
