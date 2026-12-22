from __future__ import annotations

import html
import io
import string
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from hub.services import report_resources, report_series
from hub.services.report_series import bucket as bucket  # noqa: F401
from hub.services.report_series import calendar_label, hour_counts, hour_label
from hub.services.reports import OVERLOOKED_FLOOR, Projection
from hub.services.time import local_moment

if TYPE_CHECKING:
    from hub.services.report_selection import PrintSelection

MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
DAYS = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)
PAGE_SIZES = ("letter", "a4")
BAR_HEIGHT_PT = 72


def _long_date(ms: int, timezone: str) -> str:
    local = local_moment(ms, timezone)
    return f"{MONTHS[local.month - 1]} {local.day}, {local.year}"


def _range_dates(projection: Projection) -> str:
    if projection.from_ms > projection.to_ms:
        return "Never opened"
    first = local_moment(projection.from_ms, projection.timezone)
    last = local_moment(projection.to_ms, projection.timezone)
    if first.date() == last.date():
        return f"{MONTHS[first.month - 1]} {first.day}, {first.year}"
    if (first.year, first.month) == (last.year, last.month):
        return f"{MONTHS[first.month - 1]} {first.day} to {last.day}, {first.year}"
    if first.year == last.year:
        return (
            f"{MONTHS[first.month - 1]} {first.day} to "
            f"{MONTHS[last.month - 1]} {last.day}, {first.year}"
        )
    return (
        f"{MONTHS[first.month - 1]} {first.day}, {first.year} to "
        f"{MONTHS[last.month - 1]} {last.day}, {last.year}"
    )


def _pct(part: int, total: int) -> str:
    if not total:
        return "not available"
    return f"{round(part * 100.0 / total)}%"


def _duration(minutes: float) -> str:
    if minutes < 60:
        return f"{minutes:g} min"
    whole = int(minutes)
    hours, rest = divmod(whole, 60)
    if hours and rest:
        return f"{hours} h {rest} min"
    if hours:
        return f"{hours} h"
    return f"{rest} min"


def _weekday(day: str) -> str:
    return DAYS[datetime.fromisoformat(day).weekday()]


def _languages_label(projection: Projection) -> str:
    if len(projection.languages) == 1:
        return str(projection.languages[0]["name"])
    return "All languages"


class Aggregate:
    def __init__(self, projection: Projection) -> None:
        self.total = len(projection.journeys)
        self.rows: list[dict[str, Any]] = []
        for obj in projection.objects:
            if obj["role"] != "whisper":
                continue
            object_id = str(obj["id"])
            figures = projection.object_measures(object_id)
            self.rows.append(
                {
                    "name": str(obj["name"]),
                    "location": str(obj["location"]),
                    "heard": figures.heard,
                    "noticed": figures.noticed,
                    "started": figures.started,
                    "missing": figures.missing,
                    "prompted": figures.prompted,
                    "overlooked": figures.overlooked,
                    "outage": projection.outage_minutes(object_id),
                    "problems": projection.had_problems(object_id),
                    "often_wait": figures.often_wait,
                }
            )

    def problem_count(self) -> int:
        return sum(1 for row in self.rows if row["problems"])


def daily_stack(projection: Projection) -> list[dict[str, Any]]:
    days: dict[str, dict[str, int]] = {}
    for row in projection.journeys:
        day = days.setdefault(str(row["checkout_day"]), {"finished": 0, "dnf": 0, "total": 0})
        day["total"] += 1
        if row["result"] == "finished":
            day["finished"] += 1
        elif row["result"] == "did_not_finish":
            day["dnf"] += 1
    return [{"day": day, **counts} for day, counts in sorted(days.items())]


def _series_period(projection: Projection) -> str:
    length = (
        local_moment(projection.to_ms, projection.timezone).date()
        - local_moment(projection.from_ms, projection.timezone).date()
    ).days + 1
    return "month" if length > 548 else "week" if length > 60 else "day"


def busiest_day(projection: Projection) -> str:
    best = ""
    best_count = -1
    for entry in daily_stack(projection):
        if entry["total"] > best_count:
            best, best_count = entry["day"], entry["total"]
    return _weekday(best) if best else ""


def completion_by_day_stable(projection: Projection) -> bool:
    rates = []
    for entry in daily_stack(projection):
        ended = entry["finished"] + entry["dnf"]
        rates.append(entry["finished"] * 100.0 / ended if ended else 0.0)
    if len(rates) < 2:
        return True
    return max(rates) - min(rates) <= 10.0


def summary_text(projection: Projection, aggregate: Aggregate) -> str:
    counts = projection.counts()
    ended = counts["finished"] + counts["did_not_finish"]
    if not counts["journeys"]:
        return "No journeys were recorded. No completion rate or visit timings are available."
    sentences = [
        f"{counts['journeys']} journeys in this range; "
        + (
            f"{int(round(counts['finished'] * 100.0 / ended))}% of those "
            "that ended reached the conclusion"
            if ended else "no journeys have ended yet"
        )
    ]
    several_days = len(daily_stack(projection)) > 1
    sentences[-1] += (
        ", about the same each day."
        if several_days and completion_by_day_stable(projection) else "."
    )
    busiest = busiest_day(projection) if several_days else ""
    if busiest:
        sentences.append(f"{busiest} was the busiest day.")
    reasons = {
        "heard": "fewer than half of journeys heard its whisper",
        "stopped": "fewer than half of journeys that came near it stopped to listen",
        "through": "fewer than half of journeys that started its whisper listened through",
    }
    overlooked = next((row for row in aggregate.rows if row["overlooked"]), None)
    if overlooked:
        reason = reasons[overlooked["overlooked"]]
        sentences.append(f"{overlooked['name']} was overlooked: {reason}.")
    problems = aggregate.problem_count()
    if problems:
        sentences.append(
            f"{problems} objects had problems while the exhibit was open."
        )
    return " ".join(sentences[:3])


CSS = (
    """
@page {
  size: __PAGE__;
  margin: 0.75in;
  @bottom-left {
    content: element(report-footer);
    font: 8pt "Libre Franklin"__FALLBACKS__;
    color: #5a5a5a;
  }
  @bottom-right {
    content: "Page " counter(page) " of " counter(pages);
    font: 8pt "Libre Franklin";
    color: #5a5a5a;
    width: 0.8in;
    text-align: right;
    white-space: nowrap;
  }
}
.running-footer {
  position: running(report-footer);
  overflow-wrap: anywhere;
  font: 8pt/1.35 "Libre Franklin"__FALLBACKS__;
  color: #5a5a5a;
}
@font-face {
  font-family: "Libre Franklin";
  src: url("fonts/libre-franklin-variable.woff2") format("woff2");
  font-weight: 400;
}
@font-face {
  font-family: "Libre Franklin";
  src: url("fonts/libre-franklin-variable.woff2") format("woff2");
  font-weight: 600;
}
@font-face {
  font-family: "Libre Franklin";
  src: url("fonts/libre-franklin-variable.woff2") format("woff2");
  font-weight: 700;
}
* { box-sizing: border-box; margin: 0; }
body { font: 10pt/1.45 "Libre Franklin"__FALLBACKS__; color: #1a1a1a; }
.masthead { display: flex; justify-content: space-between; align-items: center; }
.masthead img { max-width: 105pt; max-height: 22pt; }
.masthead span { font-size: 9pt; color: #5a5a5a; }
h1 {
  font: 700 52pt/1 "Libre Franklin"__FALLBACKS__;
  text-transform: uppercase;
  letter-spacing: 0.5pt;
  margin: 13pt 0 6pt;
}
.dates {
  display: flex;
  flex-wrap: wrap;
  gap: 2pt 15.65pt;
  overflow: hidden;
  font-size: 9pt;
  color: #5a5a5a;
  padding-bottom: 10pt;
  border-bottom: 1pt solid #1a1a1a;
}
.dates span { position: relative; min-width: 0; overflow-wrap: anywhere; }
.dates span::before {
  content: "";
  position: absolute;
  left: -8.15pt;
  top: 3pt;
  width: 0.65pt;
  height: 7pt;
  background: #b9b9b9;
}
.dates strong { color: #1a1a1a; font-weight: 600; }
.summary { margin: 10pt 0 12pt; max-width: 46em; }
.stats { display: flex; gap: 14pt; margin-bottom: 9pt; }
.stats div { flex: 1; }
.stats div strong { display: block; font: 700 24pt/1.1 "Libre Franklin"; }
.stats div span { font-size: 8.5pt; color: #5a5a5a; }
.headline-stats div strong { font-size: 21pt; }
.headline-stats div span { display: block; }
h2 { font-size: 11pt; margin: 12pt 0 2pt; }
.object-section + .object-section { break-before: page; }
.object-section > :is(h2, .note) { break-after: avoid; }
.object-section td { font: 8.5pt/1.16 "Libre Franklin"__FALLBACKS__; padding-block: 2pt; }
.object-section :is(th, td):not(:first-child) { text-align: right; }
.note { font-size: 8.5pt; color: #5a5a5a; margin-bottom: 6pt; }
table { border-collapse: collapse; width: 100%; }
th, td {
  text-align: left;
  font-size: 9pt;
  padding: 3pt 6pt 3pt 0;
  border-bottom: 0.5pt solid #d8d8d8;
}
th { font-size: 8pt; text-transform: uppercase; letter-spacing: 0.4pt; color: #5a5a5a; }
tr { break-inside: avoid; }
td small { color: #5a5a5a; }
.bars { display: flex; align-items: flex-end; height: 94pt; margin: 8pt 0 4pt; }
.bars .col { display: flex; flex-direction: column; align-items: center; gap: 2pt; min-width: 0; }
.bars .cap { white-space: nowrap; }
.journey-bars { padding-left: 80pt; }
.journey-bars .col { flex: 1 1 0; }
.journey-table { table-layout: fixed; }
.journey-table :is(th, td):first-child { width: 80pt; }
.journey-table :is(th, td):not(:first-child) { text-align: center; padding-right: 0; }
.bars .total { font-size: 8pt; }
.bars .stack { width: 26pt; display: flex; flex-direction: column; justify-content: flex-end; }
.bars .dnf { background: #b9b9b9; }
.bars .finished { background: #1a1a1a; }
.bars .cap { font-size: 7.5pt; color: #5a5a5a; }
.segments { display: flex; height: 14pt; border: 0.5pt solid #1a1a1a; margin: 6pt 0; }
.segments div { height: 100%; }
.segment-labels { display: flex; gap: 18pt; font-size: 8pt; color: #5a5a5a; }
.segment-labels strong { display: block; font-size: 9pt; color: #1a1a1a; }
.reliability { display: flex; gap: 30pt; margin-top: 6pt; }
.reliability .bars { height: 100pt; gap: 9pt; }
.reliability .bars:empty { display: none; }
.reliability .bars .stack { width: 14pt; }
.reliability table { width: auto; }
.issue-counts { margin-top: 8pt; }
.about p { font-size: 8.5pt; color: #3d3d3d; margin-bottom: 4pt; max-width: 60em; }
.section { break-inside: avoid; }
"""
)

BUSIEST = string.Template(
    """<div class="section">
  <h2>Busiest times</h2>
  <div class="note">Journeys started in each hour of the day. $busiest_hour</div>
  <table>
    <tr><th>Hour</th>$hour_heads</tr>
    <tr><td>Journeys</td>$hour_counts</tr>
  </table>
</div>
"""
)

PAGE = string.Template(
    """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>Exhibit report</title><style>__CSS__</style></head>
<body>
<div class="running-footer">
  echotrace report for $name ($range, $languages). Every figure is anonymous.
</div>
<div class="masthead">
  <img src="$logo" alt="Museum logo">
  <span>Exhibit report</span>
</div>
<h1>$name</h1>
<div class="dates">
  <span><strong>$range</strong></span>
  <span><strong>$languages</strong></span>
  <span>Made <strong>$made</strong></span>
</div>
<p class="summary">$summary</p>
<div class="stats headline-stats">
  <div><strong>$journeys</strong><span>Journeys</span></div>
  <div><strong>$completion</strong><span>Completion rate</span></div>
  <div><strong>$median_journey</strong><span>Median journey</span></div>
  <div><strong>$typical_listening</strong><span>Typical listening time</span></div>
  <div><strong>$median_whispers</strong><span>Median whispers heard</span></div>
</div>
<div class="section">
  <h2>Journeys over time</h2>
  <div class="note">Finished (black) and did not finish (grey), by $period.</div>
  <div class="bars journey-bars">
$day_bars
  </div>
  $day_table
</div>
$busiest_section
<div class="section">
  <h2>The Mystery Object</h2>
  <div class="note">For the $ended journeys that have ended:</div>
  <div class="segments">$segments</div>
  <div class="segment-labels">
    <div><strong>$split_first</strong>Conclusion first time</div>
    <div><strong>$split_prompt</strong>Conclusion after a prompt</div>
    <div><strong>$split_gone</strong>Prompted, did not come back</div>
    <div><strong>$split_never</strong>No prompt or conclusion</div>
  </div>
</div>
$additional_periods
$object_sections
<div class="section">
  <h2>Reliability</h2>
  <div class="note">Issues raised by $period, and time each object could not be heard
  while the exhibit was open.</div>
  <div class="reliability">
    <div class="bars">$issue_bars</div>
    <table>$reliability_rows</table>
  </div>
</div>
$more_issues
<div class="section">
  <h2>Journeys</h2>
  <div class="note">$journey_scope Every journey, with its route and prompts,
  is in the CSV data.</div>
  <div class="stats">
    <div><strong>$finished</strong><span>Finished</span></div>
    <div><strong>$dnf</strong><span>Did not finish</span></div>
    <div><strong>$in_progress</strong><span>In progress</span></div>
  </div>
</div>
<div class="section about">
  <h2>About these figures</h2>
  <p>Finished = a journey that reached the conclusion at the Mystery Object.</p>
  <p>Overlooked = fewer than half of journeys heard it, stopped to listen when near it,
  or listened through when it started; judged once 20+ journeys came near.</p>
  <p>Often a wait = more than half of its playbacks had a visitor arrive partway through,
  or wait for it to start again.</p>
  <p>Had problems = at least one Fix now issue while the exhibit was open.</p>
  <p>Median journey uses the time from check-out to the conclusion or the end of the visit.
  Typical listening time uses the first whisper and the first conclusion for finished visits.
  Unavailable timings are left out of both figures.</p>
  <p>Anonymous = a journey is one visit by one token. No names, personal details or
  token numbers are kept.</p>
</div>
</body>
</html>
"""
)


def _day_bar(entry: dict[str, Any], scale: float, period: str) -> str:
    return (
        f'<div class="col"><span class="total">{entry["total"]}</span>'
        '<div class="stack">'
        f'<div class="dnf" style="height:{round(entry["dnf"] * scale, 1)}pt"></div>'
        f'<div class="finished" style="height:{round(entry["finished"] * scale, 1)}pt"></div>'
        f'</div><span class="cap">{calendar_label(entry["day"], period)}</span></div>'
    )


def _journey_table(stack: list[dict[str, Any]], period: str) -> str:
    heads = "".join(f"<th>{calendar_label(row['day'], period)}</th>" for row in stack)
    columns = (("Journeys", "total"), ("Finished", "finished"), ("Did not finish", "dnf"))
    lines = "".join(
        f"<tr><td>{label}</td>"
        + "".join(f"<td>{row[field]}</td>" for row in stack)
        + "</tr>"
        for label, field in columns
    )
    return (
        f'<table class="journey-table"><thead><tr><th>Journeys</th>{heads}</tr></thead>'
        f"<tbody>{lines}</tbody></table>"
    )


def _remaining_periods(stack: list[dict[str, Any]], period: str, scale: float) -> str:
    return "".join(
        '<div class="section"><h2>Journeys over time (continued)</h2>'
        '<div class="bars journey-bars">'
        + "".join(_day_bar(row, scale, period) for row in stack[index:index + 8])
        + "</div>" + _journey_table(stack[index:index + 8], period) + "</div>"
        for index in range(8, len(stack), 8)
    )


def _issue_bar(day: str, count: int, scale: float, period: str) -> str:
    return (
        f'<div class="col"><span class="total">{count}</span>'
        f'<div class="stack"><div class="finished" '
        f'style="height:{round(count * scale, 1)}pt"></div></div>'
        f'<span class="cap">{calendar_label(day, period)}</span></div>'
    )


def _remaining_issues(issues: list[tuple[str, int]], period: str) -> str:
    if not issues:
        return ""
    rows = "".join(f"<tr><td>{calendar_label(day, period)}</td><td>{count}</td></tr>"
                   for day, count in issues)
    return (
        '<table class="issue-counts"><thead><tr><th>Issues over time (continued)</th>'
        f"<th>Raised</th></tr></thead><tbody>{rows}</tbody></table>"
    )


def _split_label(count: int, total: int) -> str:
    return f"{count} ({round(_segment_share(count, total))}%)"


def _segment_share(count: int, total: int) -> float:
    return count * 100.0 / total if total else 0.0


def _whole_scope(count: int) -> str:
    if count == 0:
        return "No whispering objects."
    if count == 1:
        return "The one whispering object, all languages."
    if count == 2:
        return "Both whispering objects, all languages, in story order."
    return f"All {count} whispering objects, all languages, in story order."


def _object_row(row: dict[str, Any], total: int) -> str:
    def cell(value: str, figure: str) -> str:
        if figure and row["overlooked"] == figure:
            return f"<td><strong>▲ {value}</strong></td>"
        return f"<td>{value}</td>"

    reasons = ", ".join(
        label for condition, label in (
            (row["often_wait"], "Often a wait"),
            (row["problems"], "Had problems"),
            (row["noticed"] < OVERLOOKED_FLOOR, "Not enough journeys yet"),
        )
        if condition
    )
    reason_line = f"<br><small>{reasons}</small>" if reasons else ""
    return (
        f'<tr><td><strong>{html.escape(row["name"])}</strong><br>'
        f'<small>{html.escape(row["location"])}</small>{reason_line}</td>'
        f'{cell(_pct(row["heard"], total), "heard")}'
        f'{cell(_pct(row["started"], row["noticed"]), "stopped")}'
        f'{cell(_pct(row["heard"], row["started"]), "through")}'
        f"{cell(_pct(row['missing'], row['prompted']), '')}</tr>"
    )


def _object_sections(aggregate: Aggregate) -> str:
    sections: list[str] = []
    count = len(aggregate.rows)
    position = 0
    while position < max(count, 1):
        stop = min(position + 24, count)
        title = "Objects (continued)" if position else "Objects"
        scope = (
            f"Objects {position + 1} to {stop} of {count}."
            if position
            else _whole_scope(count)
        )
        body = "\n".join(_object_row(row, aggregate.total) for row in aggregate.rows[position:stop])
        sections.append(
            f'<div class="object-section"><h2>{title}</h2><div class="note">{scope} '
            "▲ marks the figure that makes an object Overlooked.</div><table><thead>"
            "<tr><th>Object</th><th>Heard by</th><th>Stopped to listen</th>"
            "<th>Listened through</th><th>Missing when prompted</th></tr>"
            f"</thead><tbody>{body}</tbody></table></div>"
        )
        position += 24
    return "\n".join(sections)


def _selected_objects(selection: PrintSelection, dates: str) -> str:
    lines = []
    for row in selection.objects:
        notes = ". ".join(label for condition, label in (
            (row["wait"], "Often a wait"), (row["problems"], "Had problems"),
            (not row["enough"], "Not enough journeys yet"),
            (row["updated"], f"Whisper updated {row['updated']}"),
        ) if condition)
        title = f'<strong>{html.escape(row["name"])}</strong><br>{html.escape(row["location"])}'
        if notes:
            title += f"<br><small>{html.escape(notes)}.</small>"
        cells = []
        for key in ("heard", "stopped", "through", "next", "missing", "last"):
            value = row[key]
            shown = ("–" if value is None or value == "" else
                     f"{value}%" if isinstance(value, int) else html.escape(value))
            if key in row["failing"]:
                shown = f"<strong>▲ {shown}</strong>"
            cells.append(f"<td>{shown}</td>")
        lines.append(f"<tr><td>{title}</td>{''.join(cells)}</tr>")
    if not lines:
        lines.append('<tr><td colspan="7">No objects match.</td></tr>')
    scope = html.escape(f"{dates}. {selection.objects_scope}.")
    sections = []
    for start in range(0, len(lines), 16):
        content = "".join(lines[start:start + 16])
        title = "Objects (continued)" if start else "Objects"
        sections.append(
            f'<div class="object-section"><h2>{title}</h2><div class="note">{scope}</div>'
            "<table><thead><tr><th>Object</th><th>Heard by</th><th>Stopped to listen</th>"
            "<th>Listened through</th><th>Usually heard next</th>"
            "<th>Missing when prompted</th><th>Last heard, did not finish</th>"
            f"</tr></thead><tbody>{content}</tbody></table></div>"
        )
    return "".join(sections)


def render(
    projection: Projection, page_size: str, exported_ms: int, museum_logo: Path | None = None,
    *, selection: PrintSelection | None = None,
) -> bytes:
    if page_size not in PAGE_SIZES:
        raise ValueError(f"unknown page size {page_size}")
    from weasyprint import HTML  # type: ignore[import-untyped]
    from weasyprint.urls import (  # type: ignore[import-untyped]
        FatalURLFetchingError,
        URLFetcherResponse,
    )

    languages = selection.languages if selection else _languages_label(projection)
    texts = [projection.name, projection.name.upper(), languages]
    if selection:
        texts.extend((selection.objects_scope, selection.journeys_scope))
    texts.extend(str(obj[field]) for obj in projection.objects for field in ("name", "location"))
    selected_fonts = report_resources.fonts_for(texts)
    static = report_resources.STATIC
    allowed = {
        "fonts/libre-franklin-variable.woff2": (
            static / "fonts/libre-franklin-variable.woff2", "font/woff2"
        ),
        "icons/logo-light.svg": (static / "icons/logo-light.svg", "image/svg+xml"),
    }
    for font in selected_fonts:
        allowed[f"fonts/{font.file}"] = (report_resources.FONTS / font.file, "font/ttf")
    custom_logo = report_resources.logo(museum_logo) if museum_logo is not None else None

    def fetch(url: str) -> URLFetcherResponse:
        if not url.startswith(report_resources.BASE_URL):
            raise FatalURLFetchingError("The report referred to an unapproved resource")
        key = url.removeprefix(report_resources.BASE_URL)
        if key == "museum-logo" and custom_logo:
            data, mime = custom_logo
        elif key in allowed:
            file, mime = allowed[key]
            data = file.read_bytes()
        else:
            raise FatalURLFetchingError("The report referred to an unapproved resource")
        return URLFetcherResponse(url, data, {"Content-Type": mime})

    aggregate = Aggregate(projection)
    period = selection.period if selection else _series_period(projection)
    if selection:
        stack, issues = report_series.series(
            projection, selection.first, selection.last, period,
        )
    else:
        stack = [
            {"day": key, "total": total, "finished": finished, "dnf": dnf}
            for key, (total, finished, dnf) in sorted(
                report_series.journey_counts(projection, period).items()
            )
        ]
        issues = sorted(report_series.issue_counts(projection, period).items())
    scale = BAR_HEIGHT_PT / (max((int(entry["total"]) for entry in stack), default=0) or 1)
    hours = hour_counts(projection)
    busiest = max(hours, key=lambda item: item[1])[0] if hours else 0
    busiest_section = "" if period == "hour" else BUSIEST.substitute(
        busiest_hour=(
            f"Busiest: {hour_label(busiest)} to {hour_label(busiest + 1)}."
            if any(count for _, count in hours) else "No journeys started in the open hours."
        ),
        hour_heads="".join(f"<th>{hour_label(hour)}</th>" for hour, _ in hours),
        hour_counts="".join(f"<td>{count}</td>" for _, count in hours),
    )
    issue_scale = 80 / (max((count for _, count in issues), default=0) or 1)
    split = projection.mystery_split()
    ended = (
        split["first_time"] + split["after_prompt"] + split["prompted_gone"] + split["never"]
    )
    counts = projection.counts()
    journey_counts = selection.journey_counts if selection else counts
    median = projection.median_journey()
    listening = projection.typical_listening()
    med_whispers = projection.median_whispers()
    fallbacks = "".join(f', "{font.family}"' for font in selected_fonts)
    faces = "\n".join(
        f'@font-face {{ font-family: "{font.family}"; src: url("fonts/{font.file}"); }}'
        for font in selected_fonts
    )
    css = faces + CSS.replace("__PAGE__", "Letter" if page_size == "letter" else "A4")
    css = css.replace("__FALLBACKS__", fallbacks)
    body = PAGE.substitute(
        name=html.escape(projection.name),
        logo="museum-logo" if custom_logo else "icons/logo-light.svg",
        range=_range_dates(projection),
        languages=html.escape(languages),
        made=_long_date(exported_ms, projection.timezone),
        summary=html.escape(summary_text(projection, aggregate)),
        journeys=str(counts["journeys"]),
        completion=projection.completion_rate() or "not available",
        median_journey=f"{median} min" if median else "not available",
        typical_listening=f"{float(listening):g} min" if listening else "not available",
        median_whispers=(
            f"{float(med_whispers):g} of {len(aggregate.rows)}"
            if med_whispers else "not available"
        ),
        period=period,
        day_bars="\n".join(_day_bar(entry, scale, period) for entry in stack[:8]),
        day_table=_journey_table(stack[:8], period),
        additional_periods=_remaining_periods(stack, period, scale),
        busiest_section=busiest_section,
        ended=str(ended),
        segments="".join(
            f'<div style="width:{_segment_share(split[key], ended)}%;'
            f'background:{shade}"></div>'
            for key, shade in (
                ("first_time", "#1a1a1a"),
                ("after_prompt", "#5a5a5a"),
                ("prompted_gone", "#b9b9b9"),
                ("never", "#ffffff"),
            )
        ),
        split_first=_split_label(split["first_time"], ended),
        split_prompt=_split_label(split["after_prompt"], ended),
        split_gone=_split_label(split["prompted_gone"], ended),
        split_never=_split_label(split["never"], ended),
        object_sections=(_selected_objects(selection, _range_dates(projection))
                         if selection else _object_sections(aggregate)),
        issue_bars="\n".join(
            _issue_bar(day, count, issue_scale, period) for day, count in issues[:8]
        ),
        more_issues=_remaining_issues(issues[8:], period),
        reliability_rows="\n".join(
            f"<tr><td>{html.escape(row['name'])}</td><td>{_duration(row['outage'])}</td></tr>"
            for row in projection.outage_list()
        )
        + "<tr><td>Every other object</td><td>None</td></tr>",
        journey_scope=html.escape(selection.journeys_scope + ".") if selection else "",
        finished=str(journey_counts["finished"]),
        dnf=str(journey_counts["did_not_finish"]),
        in_progress=str(journey_counts["in_progress"]),
    )
    document = body.replace("__CSS__", css)
    pdf: bytes = HTML(
        string=document, base_url=report_resources.BASE_URL, url_fetcher=fetch
    ).write_pdf()
    return pdf


PAGE_BOXES = {"letter": (612.0, 792.0), "a4": (595.28, 841.89)}


def validate(
    data: bytes,
    page_size: str,
    required: Sequence[str],
    forbidden: Sequence[str],
) -> None:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    if not reader.pages:
        raise ValueError("the report has no pages")
    width, height = PAGE_BOXES[page_size]
    for page in reader.pages:
        box = page.mediabox
        if abs(float(box.width) - width) > 1 or abs(float(box.height) - height) > 1:
            raise ValueError(f"the page size is not {page_size}")
    pages = [" ".join((page.extract_text() or "").split()) for page in reader.pages]
    text = " ".join(pages)
    if "\ufffd" in text:
        raise ValueError("The report contains unmapped text")
    for phrase in required:
        if phrase not in text:
            raise ValueError(f"the report is missing {phrase}")
    if "Every figure is anonymous" in required and any(
        "Every figure is anonymous" not in page for page in pages
    ):
        raise ValueError("a report page is missing its anonymity footer")
    for phrase in forbidden:
        if phrase in text:
            raise ValueError(f"the report contains {phrase}")
