import sqlite3
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from statistics import median
from zoneinfo import ZoneInfo

from hub.services.time import Moment
from hub.services.visits import installation


@dataclass(frozen=True)
class Today:
    tokens_out: int
    tokens_at_desk: int
    registered_tokens: int
    checkouts: int
    whispers_heard: int
    heard_objects: int
    objects: int
    whispering_objects: int
    conclusions_reached: int
    last_whisper: datetime | None
    last_whisper_object: str | None


@dataclass(frozen=True)
class HeardRank:
    names: tuple[str, ...]
    journeys: int


@dataclass(frozen=True)
class CloseSnapshot:
    today: Today
    checked_out: int
    returned: int
    concluded_from_today: int
    typical_listening_ms: float | None
    journeys_hearing_or_started_today: int
    most_heard: HeardRank
    least_heard: HeardRank
    issues_raised: int
    issues_resolved: int

    @property
    def conclusion_share(self) -> int | None:
        if not self.checked_out:
            return None
        return round(100 * self.concluded_from_today / self.checked_out)


@dataclass(frozen=True)
class LocalDay:
    date: str
    timezone: ZoneInfo
    start_ms: int
    end_ms: int

    @classmethod
    def at(cls, now: Moment, timezone: str) -> "LocalDay":
        zone = ZoneInfo(timezone)
        date = datetime.fromtimestamp(now.wall_ms / 1000, zone).date()
        start = datetime.combine(date, time.min, zone)
        end = datetime.combine(date + timedelta(days=1), time.min, zone)
        return cls(
            date.isoformat(), zone, int(start.timestamp() * 1000), int(end.timestamp() * 1000),
        )


def _today(db: sqlite3.Connection, story: str | None, day: LocalDay) -> Today:
    row = db.execute(
        """
        WITH latest_credit AS (
            SELECT r.occurred_ms,js.object_id FROM report_event r
            JOIN journey_step js ON js.event_id=r.id
            WHERE r.story_id=:story AND r.kind='whisper.heard'
            ORDER BY r.occurred_ms DESC,r.id DESC LIMIT 1
        )
        SELECT (SELECT count(*) FROM token WHERE state='out') AS tokens_out,
               (SELECT count(*) FROM token WHERE state='desk') AS tokens_at_desk,
               (SELECT count(*) FROM token WHERE state!='retired') AS registered_tokens,
               (SELECT coalesce(sum(started),0) FROM daily_total
                WHERE story_id=:story AND day=:day) AS checkouts,
               (SELECT count(*) FROM journey WHERE story_id=:story
                AND conclusion_ms>=:start AND conclusion_ms<:end) AS conclusions,
               count(*) AS heard,count(DISTINCT js.object_id) AS heard_objects,
               (SELECT count(*) FROM object WHERE story_id=:story AND removed_ms IS NULL)
                   AS objects,
               (SELECT count(*) FROM object WHERE story_id=:story AND removed_ms IS NULL
                   AND role!='mystery') AS whispering_objects,
               (SELECT occurred_ms FROM latest_credit) AS latest,
               (SELECT name FROM latest_credit l JOIN object o ON o.id=l.object_id) AS latest_object
        FROM report_event r JOIN journey_step js ON js.event_id=r.id
        WHERE r.story_id=:story AND r.kind='whisper.heard'
          AND r.occurred_ms>=:start AND r.occurred_ms<:end
        """,
        {"story": story, "day": day.date, "start": day.start_ms, "end": day.end_ms},
    ).fetchone()
    latest = row["latest"]
    return Today(
        tokens_out=row["tokens_out"], tokens_at_desk=row["tokens_at_desk"],
        registered_tokens=row["registered_tokens"], checkouts=row["checkouts"],
        whispers_heard=row["heard"], heard_objects=row["heard_objects"],
        objects=row["objects"], whispering_objects=row["whispering_objects"],
        conclusions_reached=row["conclusions"],
        last_whisper=None if latest is None
        else datetime.fromtimestamp(latest / 1000, day.timezone),
        last_whisper_object=row["latest_object"],
    )


def dashboard_snapshot(db: sqlite3.Connection, now: Moment) -> Today:
    db.execute("SAVEPOINT operation_snapshot")
    try:
        current = installation(db)
        return _today(db, current["story_id"], LocalDay.at(now, current["timezone"]))
    finally:
        db.execute("RELEASE operation_snapshot")


def close_snapshot(db: sqlite3.Connection, now: Moment) -> CloseSnapshot:
    db.execute("SAVEPOINT operation_snapshot")
    try:
        current = installation(db)
        story = current["story_id"]
        day = LocalDay.at(now, current["timezone"])
        return _close(db, story, day, _today(db, story, day))
    finally:
        db.execute("RELEASE operation_snapshot")


def _close(db: sqlite3.Connection, story: str | None, day: LocalDay, today: Today) -> CloseSnapshot:
    scope = (story, day.start_ms, day.end_ms)
    concluded = db.execute(
        "SELECT coalesce(sum(finished),0)"
        " FROM daily_total WHERE story_id=? AND day=?", (story, day.date),
    ).fetchone()[0]
    returned = db.execute(
        "SELECT count(*) FROM report_event WHERE story_id=? AND kind='checkin'"
        " AND occurred_ms>=? AND occurred_ms<?", scope,
    ).fetchone()[0]
    timings = [
        row[0] for row in db.execute(
            "SELECT listening_ms FROM journey WHERE story_id=? AND conclusion_ms>=?"
            " AND conclusion_ms<? AND listening_ms IS NOT NULL", scope,
        )
    ]
    raised, resolved = db.execute(
        """
        SELECT count(CASE WHEN raised_ms>=:start AND raised_ms<:end THEN 1 END),
               count(CASE WHEN resolved_ms>=:start AND resolved_ms<:end THEN 1 END)
        FROM issue_fact WHERE story_id=:story OR story_id IS NULL
        """, {"story": story, "start": day.start_ms, "end": day.end_ms},
    ).fetchone()
    heard = db.execute(
        """
        SELECT o.name,count(DISTINCT js.journey_id) AS visits FROM report_event r
        JOIN journey_step js ON js.event_id=r.id
        JOIN object o ON o.id=js.object_id
        WHERE r.story_id=? AND r.kind='whisper.heard' AND r.occurred_ms>=? AND r.occurred_ms<?
        GROUP BY o.id ORDER BY o.position,o.id
        """, scope,
    ).fetchall()
    journey_count = db.execute(
        "SELECT count(*) FROM (SELECT id FROM journey WHERE story_id=:story AND checkout_day=:day"
        " UNION SELECT js.journey_id FROM report_event r JOIN journey_step js ON js.event_id=r.id"
        " WHERE r.story_id=:story AND r.kind='whisper.heard'"
        " AND r.occurred_ms>=:start AND r.occurred_ms<:end)",
        {"story": story, "day": day.date, "start": day.start_ms, "end": day.end_ms},
    ).fetchone()[0]
    counts = [row["visits"] for row in heard]
    return CloseSnapshot(
        today, today.checkouts, returned, concluded, median(timings) if timings else None,
        journey_count,
        _rank(heard, max(counts, default=0)), _rank(heard, min(counts, default=0)),
        raised, resolved,
    )


def _rank(rows: list[sqlite3.Row], amount: int) -> HeardRank:
    return HeardRank(tuple(row["name"] for row in rows if row["visits"] == amount), amount)
