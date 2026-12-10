from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from sqlite3 import Connection
from threading import Barrier
from uuid import uuid4

import pytest

from hub.db.store import connect
from hub.services.exhibit import Exhibit
from hub.services.time import Moment

START = Moment(1_780_000_000_000, 1000, "boot-a", True)
END = Moment(1_780_000_015_000, 16_000, "boot-a", True)


def test_close_is_atomic_and_keeps_anonymous_journeys(
    gallery: Connection,
    ids: dict[str, str],
) -> None:
    exhibit = Exhibit(gallery)
    assert exhibit.open("open", START) == exhibit.open("open", START)
    first = exhibit.check_out("a", ids["token_a"], ids["en"], START)
    assert exhibit.check_out("a", ids["token_a"], ids["en"], START) == first
    exhibit.check_out("b", ids["token_b"], ids["fr"], START)
    seen = frozenset({ids["token_a"]})
    assert exhibit.close("close", seen, END) == exhibit.close("close", seen, END)
    assert not exhibit.admitting()
    assert not gallery.execute("SELECT * FROM active_visit").fetchone()
    states = gallery.execute("SELECT state FROM token ORDER BY number").fetchall()
    assert [state[0] for state in states] == ["desk", "lost"]
    assert gallery.execute(
        "SELECT COUNT(*),sum(duration_ms) FROM journey WHERE result='did_not_finish'"
    ).fetchone()[:] == (2, 30_000)
    with pytest.raises(ValueError, match="closed"):
        exhibit.check_out("too-late", ids["token_a"], ids["en"], END)


def test_clock_recovery_keeps_the_last_exhibit_state_and_visits(
    gallery: Connection,
    ids: dict[str, str],
) -> None:
    running = Exhibit(gallery)
    running.open("open", START)
    journey = running.check_out("take", ids["token_a"], ids["en"], START)
    recovering = Exhibit(gallery, clock_recovery=True)
    assert recovering.can_set_clock()
    assert not recovering.admitting()
    with pytest.raises(ValueError, match="paused"):
        recovering.close("close", frozenset(), END)
    with pytest.raises(ValueError, match="repair"):
        recovering.confirm_clock(False, END.wall_ms)
    recovering.confirm_clock(True, END.wall_ms)
    assert recovering.admitting() and not recovering.can_set_clock()
    assert gallery.execute("SELECT journey_id FROM active_visit").fetchone()[0] == journey


def test_open_needs_published_media_but_can_accept_a_silent_node(
    gallery: Connection,
    ids: dict[str, str],
) -> None:
    gallery.execute(
        "UPDATE content_revision SET transcript_digest=NULL WHERE id=?", (ids["fr_end"],)
    )
    with pytest.raises(ValueError, match="not ready"):
        Exhibit(gallery).open("before-complete", START)
    gallery.execute("UPDATE content_revision SET transcript_digest=audio_digest")
    gallery.execute(
        "INSERT INTO content_revision VALUES (?,?,?,?,'prompt',?,?,NULL,0,1)",
        (str(uuid4()), ids["story"], ids["whisper"], ids["fr"], "a" * 64, "a" * 64),
    )
    Exhibit(gallery).open("content-ready", START)
    assert Exhibit(gallery).admitting()


def test_racing_checkout_cannot_survive_close(
    gallery: Connection,
    ids: dict[str, str],
    tmp_path: Path,
) -> None:
    Exhibit(gallery).open("start", START)
    barrier = Barrier(2)

    def close() -> None:
        with connect(tmp_path / "hub.db") as db:
            barrier.wait()
            Exhibit(db).close("end", frozenset(), END)

    def checkout() -> None:
        with connect(tmp_path / "hub.db") as db:
            barrier.wait()
            try:
                Exhibit(db).check_out("take", ids["token_a"], ids["en"], START)
            except ValueError as exc:
                assert "closed" in str(exc)

    with ThreadPoolExecutor() as workers:
        outcomes = [workers.submit(action) for action in (close, checkout)]
        for outcome in outcomes:
            outcome.result()
    assert not gallery.execute("SELECT 1 FROM active_visit").fetchone()
    assert (
        gallery.execute("SELECT COUNT(*) FROM journey WHERE result='in_progress'").fetchone()[0]
        == 0
    )
