import sqlite3
from dataclasses import dataclass
from datetime import date
from typing import Any

from hub.services import report_view as view
from hub.services.reports import Projection


@dataclass(frozen=True)
class PrintSelection:
    period: str
    first: date
    last: date
    languages: str
    objects: list[dict[str, Any]]
    objects_scope: str
    journey_counts: dict[str, int]
    journeys_scope: str

    @property
    def today(self) -> bool:
        return self.period == "hour"


def export_selection(
    db: sqlite3.Connection, projection: Projection, saved: dict[str, Any],
) -> PrintSelection:
    choices = view.journey_languages(db, saved["story"])

    def scope(key: str) -> tuple[Projection, str]:
        ids = tuple(saved.get(key) or saved.get("languages", ()))
        label = ", ".join(choices[key] for key in ids) if ids else "All languages"
        if not ids or ids == tuple(saved.get("languages", ())):
            return projection, label
        return Projection(
            db, saved["story"], projection.from_ms, projection.to_ms, ids,
            as_of_ms=saved["as_of_ms"],
        ), label

    window = view.ReportRange(
        saved["range"], date.fromisoformat(saved["from"]), date.fromisoformat(saved["to"]),
        projection.from_ms, projection.to_ms,
    )
    object_projection, object_languages = scope("object_languages")
    journey_projection, journey_languages = scope("journey_languages")
    _, rows, _, find, chip, order, reverse = view.filtered_objects(
        object_projection, saved["find"], saved["object_chip"], saved["sort"], saved["reverse"],
    )
    filters = {
        "overlooked": "Overlooked", "wait": "Often a wait",
        "problems": "Had problems", "all": "All",
    }
    object_scope = [object_languages, f"Objects: {filters[chip]}"]
    if find:
        object_scope.append("Object search applied")
    labels = {
        "name": "Object", "heard": "Heard by", "stopped": "Stopped to listen",
        "through": "Listened through", "next": "Usually heard next",
        "missing": "Missing when prompted", "last": "Last heard, did not finish",
    }
    object_scope.append(
        f"{labels[order]}, {'descending' if reverse else 'ascending'}" if order else "Story order"
    )
    result = saved["journey_chip"]
    counts = dict.fromkeys(view.RESULTS, 0)
    for journey in journey_projection.journeys:
        status = journey["result"]
        if result == "all" or result == status:
            counts[status] += 1
    journey_scope = f"{journey_languages}. Journeys: {view.RESULTS.get(result, 'All')}"
    return PrintSelection(
        window.period, window.first, window.last, scope("languages")[1], rows,
        ". ".join(object_scope), counts, journey_scope,
    )
