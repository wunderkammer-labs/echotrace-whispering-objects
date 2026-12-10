import sqlite3
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

import pytest

from hub.db.store import connect, migrate


@pytest.fixture
def ids() -> dict[str, str]:
    names = (
        "story",
        "en",
        "fr",
        "whisper",
        "mystery",
        "token_a",
        "token_b",
        "en_audio",
        "fr_audio",
        "en_general",
        "en_end",
        "fr_general",
        "fr_end",
    )
    return {name: str(UUID(int=index)) for index, name in enumerate(names, start=1)}


@pytest.fixture
def gallery(tmp_path: Path, ids: dict[str, str]) -> Iterator[sqlite3.Connection]:
    db = connect(tmp_path / "hub.db")
    migrate(db)
    story = ids["story"]
    db.execute("INSERT INTO story(id,name) VALUES (?,'Fixture story')", (story,))
    for tag, label in (("en", "English"), ("fr", "French")):
        db.execute(
            "INSERT INTO language(id,story_id,tag,name,published) VALUES (?,?,?,?,1)",
            (ids[tag], story, tag, label),
        )
    db.execute("UPDATE story SET main_language_id=? WHERE id=?", (ids["en"], story))
    db.execute("UPDATE installation SET story_id=?,timezone='America/Detroit' WHERE id=1", (story,))
    for pos, role in enumerate(("whisper", "mystery")):
        db.execute(
            "INSERT INTO object(id,story_id,public_id,role,name,position,added_ms)"
            " VALUES (?,?,?,?,?,?,0)",
            (ids[role], story, role, role, role.title(), pos),
        )
    digest = "a" * 64
    db.execute("INSERT INTO asset VALUES (?,1,'audio/wav',0)", (digest,))
    for tag in ("en", "fr"):
        for purpose, obj, suffix in (
            ("whisper", "whisper", "audio"),
            ("general", "mystery", "general"),
            ("conclusion", "mystery", "end"),
        ):
            db.execute(
                "INSERT INTO content_revision VALUES (?,?,?,?,?,?,?,NULL,0,1)",
                (ids[f"{tag}_{suffix}"], story, ids[obj], ids[tag], purpose, digest, digest),
            )
    db.execute("INSERT INTO node VALUES ('n1','whisper','2.0.0','n1-cert',0)")
    db.execute("INSERT INTO object_node VALUES (?,'n1')", (ids["whisper"],))
    for number, key in (("07", "token_a"), ("08", "token_b")):
        db.execute("INSERT INTO token(id,number) VALUES (?,?)", (ids[key], number))
        db.execute(
            "INSERT INTO token_pairing VALUES (?,?,?)",
            (ids[key], f"beacon-{number}", f"nfc-{number}"),
        )
    yield db
    db.close()
