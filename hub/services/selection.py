import sqlite3


def decide(db: sqlite3.Connection, journey_id: str) -> dict[str, str] | None:
    row = db.execute(
        "SELECT j.story_id, coalesce(a.language_id,j.checkout_language_id) AS language_id,"
        " s.completion_mode,s.completion_count FROM journey j JOIN story s ON s.id=j.story_id"
        " LEFT JOIN active_visit a ON a.journey_id=j.id WHERE j.id=?",
        (journey_id,),
    ).fetchone()
    if row is None:
        return None
    story = str(row["story_id"])
    language = str(row["language_id"])
    published = db.execute(
        "SELECT published FROM language WHERE id=?", (language,)
    ).fetchone()
    if published is not None and not published[0]:
        main = db.execute(
            "SELECT main_language_id FROM story WHERE id=?", (story,)
        ).fetchone()[0]
        if main is not None:
            language = str(main)
    mode = str(row["completion_mode"])
    live = [
        str(found[0])
        for found in db.execute(
            "SELECT id FROM object WHERE story_id=? AND role='whisper'"
            " AND removed_ms IS NULL ORDER BY position",
            (story,),
        )
    ]
    heard = {
        str(found[0])
        for found in db.execute(
            "SELECT object_id FROM journey_object WHERE journey_id=? AND heard=1",
            (journey_id,),
        )
    }
    missing = [object_id for object_id in live if object_id not in heard]
    if mode == "count":
        enough = len(live) - len(missing) >= int(row["completion_count"] or 0)
    else:
        if mode == "set":
            missing = [
                object_id
                for object_id in missing
                if db.execute(
                    "SELECT 1 FROM required_object WHERE story_id=? AND object_id=?",
                    (story, object_id),
                ).fetchone() is not None
            ]
        enough = not missing
    mystery = db.execute(
        "SELECT id FROM object WHERE story_id=? AND role='mystery' AND removed_ms IS NULL",
        (story,),
    ).fetchone()
    if mystery is None:
        return None
    mystery_id = str(mystery[0])
    if enough:
        revision = current(db, mystery_id, language, "conclusion")
        if revision is None:
            return None
        return {
            "kind": "conclusion",
            "object": mystery_id,
            "revision": revision,
            "language": language,
        }
    if missing:
        first = missing[0]
        revision = current(db, first, language, "prompt")
        if revision is not None:
            return {"kind": "prompt", "object": first, "revision": revision, "language": language}
        revision = current(db, mystery_id, language, "general")
        if revision is not None:
            return {
                "kind": "general",
                "object": mystery_id,
                "revision": revision,
                "language": language,
            }
    return None


def current(
    db: sqlite3.Connection, object_id: str, language_id: str, purpose: str
) -> str | None:
    row = db.execute(
        "SELECT id FROM content_revision WHERE object_id=? AND language_id=?"
        " AND purpose=? AND current=1",
        (object_id, language_id, purpose),
    ).fetchone()
    return None if row is None else str(row[0])
