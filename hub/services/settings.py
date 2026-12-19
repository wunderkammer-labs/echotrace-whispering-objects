import sqlite3
from dataclasses import dataclass

from hub.db.store import mutation

MYSTERY_VOLUME_START = 50
OBJECT_VOLUME_START = 70


@dataclass(frozen=True)
class ObjectSettings:
    notice_mm: int
    lean_mm: int
    listen_mm: int
    volume: int
    light: bool


def set_defaults(db: sqlite3.Connection, settings: ObjectSettings) -> None:
    values = (
        settings.notice_mm,
        settings.lean_mm,
        settings.listen_mm,
        settings.volume,
        settings.light,
    )
    with mutation(db):
        prior = db.execute(
            "SELECT notice_mm,lean_mm,listen_mm,volume,light FROM object_defaults WHERE id=1"
        ).fetchone()
        if tuple(prior) != values:
            db.execute(
                "UPDATE object_defaults SET notice_mm=?,lean_mm=?,listen_mm=?,volume=?,light=?"
                " WHERE id=1",
                values,
            )
            db.execute("UPDATE installation SET settings_epoch=settings_epoch+1 WHERE id=1")


def object_settings(
    db: sqlite3.Connection, object_id: str, mystery: bool = False
) -> ObjectSettings:
    row = db.execute(
        """
        SELECT coalesce(o.notice_mm,d.notice_mm),coalesce(o.lean_mm,d.lean_mm),
               coalesce(o.listen_mm,d.listen_mm),o.volume AS own_volume,
               coalesce(o.volume,d.volume) AS volume,coalesce(o.light,d.light)
        FROM object_defaults AS d LEFT JOIN object_override AS o ON o.object_id=? WHERE d.id=1
        """,
        (object_id,),
    ).fetchone()
    # The Mystery Object's volume is its own starting value, never the Object defaults.
    volume = row["own_volume"] if mystery else row["volume"]
    if volume is None:
        volume = MYSTERY_VOLUME_START if mystery else OBJECT_VOLUME_START
    return ObjectSettings(row[0], row[1], row[2], volume, bool(row[5]))


def set_override(db: sqlite3.Connection, object_id: str, settings: ObjectSettings) -> None:
    with mutation(db):
        db.execute(
            "INSERT INTO object_override VALUES (?,?,?,?,?,?) ON CONFLICT(object_id) DO UPDATE SET"
            " notice_mm=excluded.notice_mm, lean_mm=excluded.lean_mm, listen_mm=excluded.listen_mm,"
            " volume=excluded.volume, light=excluded.light",
            (
                object_id,
                settings.notice_mm,
                settings.lean_mm,
                settings.listen_mm,
                settings.volume,
                settings.light,
            ),
        )
        db.execute("UPDATE installation SET settings_epoch=settings_epoch+1 WHERE id=1")
