from sqlite3 import Connection
from uuid import uuid4

import pytest

from shared.mqtt_topics import Envelope
from tests.unit.visit_harness import NODE0, WALL0, Visit


def with_reader(gallery: Connection, ids: dict[str, str]) -> tuple[Visit, Visit]:
    gallery.execute("INSERT INTO node VALUES ('n2','mystery','2.0.0','n2-cert',0)")
    gallery.execute("INSERT INTO object_node VALUES (?,'n2')", (ids["mystery"],))
    whisper = Visit(gallery, ids)
    return whisper, Visit(gallery, ids, node="n2", joining=whisper)


def mystery(visit: Visit, kind: str, node_ms: int, placement: str, version: str) -> Envelope:
    return visit.event(
        kind,
        node_ms,
        object=visit.ids["mystery"],
        playback=str(uuid4()),
        language=visit.language,
        version=visit.ids[version],
        placement=placement,
    )


def placed(visit: Visit, kind: str, node_ms: int, placement: str) -> Envelope:
    return visit.event(kind, node_ms, object=visit.ids["mystery"], placement=placement)


def journey(db: Connection) -> dict[str, object]:
    return dict(db.execute("SELECT * FROM journey").fetchone())


def test_hearing_the_whisper_then_finishing_at_the_mystery_object(
    gallery: Connection, ids: dict[str, str]
) -> None:
    whisper, reader = with_reader(gallery, ids)
    notice = whisper.event("notice", NODE0 + 100, object=ids["whisper"])
    assert whisper.deliver(notice, 100) == "accepted"
    playback = str(uuid4())
    assert whisper.deliver(whisper.whisper(playback, NODE0 + 500), 500) == "accepted"
    assert (
        whisper.deliver(whisper.whisper(playback, NODE0 + 1_500, "whisper.heard"), 1_500)
        == "accepted"
    )
    assert (
        whisper.deliver(whisper.whisper(playback, NODE0 + 2_000, "playback.ended"), 2_000)
        == "accepted"
    )
    with pytest.raises(ValueError, match="no longer available"):
        whisper.deliver(whisper.whisper(playback, NODE0 + 2_100, "whisper.heard"), 2_100)
    facts = gallery.execute("SELECT noticed,started,heard FROM journey_object").fetchone()
    assert tuple(facts) == (1, 1, 1)
    reader.health(NODE0 + 3_000, 3_000)
    assert reader.lease(NODE0 + 3_000, 3_000) is not None
    spot = str(uuid4())
    assert reader.deliver(placed(reader, "placement", NODE0 + 3_100, spot), 3_100) == "accepted"
    ending = mystery(reader, "conclusion.started", NODE0 + 3_200, spot, "fr_end")
    assert reader.deliver(ending, 3_200) == "accepted"
    assert reader.deliver(placed(reader, "removal", NODE0 + 3_300, spot), 3_300) == "accepted"
    finished = journey(gallery)
    assert finished["result"] == "finished"
    assert finished["conclusion_ms"] == WALL0 + 3_200
    assert finished["duration_ms"] == 3_200
    assert finished["listening_ms"] == 2_700
    placement = gallery.execute("SELECT outcome,removed_ms FROM placement_fact").fetchone()
    assert tuple(placement) == ("conclusion", WALL0 + 3_300)
    assert gallery.execute("SELECT finished FROM daily_total").fetchone()[0] == 1


def test_finishing_without_a_whisper_has_duration_but_no_listening_time(
    gallery: Connection, ids: dict[str, str]
) -> None:
    _, reader = with_reader(gallery, ids)
    spot = str(uuid4())
    assert reader.deliver(placed(reader, "placement", NODE0 + 100, spot), 100) == "accepted"
    assert (
        reader.deliver(mystery(reader, "conclusion.started", NODE0 + 200, spot, "fr_end"), 200)
        == "accepted"
    )
    finished = journey(gallery)
    assert (finished["duration_ms"], finished["listening_ms"]) == (200, None)


def test_a_prompt_records_what_is_still_missing_and_takes_one_outcome(
    gallery: Connection, ids: dict[str, str]
) -> None:
    _, reader = with_reader(gallery, ids)
    spot = str(uuid4())
    assert reader.deliver(placed(reader, "placement", NODE0 + 100, spot), 100) == "accepted"
    assert (
        reader.deliver(mystery(reader, "prompt.started", NODE0 + 200, spot, "fr_general"), 200)
        == "accepted"
    )
    missing = [row[0] for row in gallery.execute("SELECT object_id FROM placement_missing")]
    assert missing == [ids["whisper"]]
    with pytest.raises(ValueError, match="already has an outcome"):
        reader.deliver(mystery(reader, "conclusion.started", NODE0 + 300, spot, "fr_end"), 300)
    assert journey(gallery)["result"] == "in_progress"


def test_a_removed_or_unknown_placement_cannot_end_the_story(
    gallery: Connection, ids: dict[str, str]
) -> None:
    _, reader = with_reader(gallery, ids)
    spot = str(uuid4())
    with pytest.raises(ValueError, match="no longer active"):
        reader.deliver(placed(reader, "removal", NODE0 + 50, spot), 50)
    assert reader.deliver(placed(reader, "placement", NODE0 + 100, spot), 100) == "accepted"
    assert reader.deliver(placed(reader, "removal", NODE0 + 150, spot), 150) == "accepted"
    with pytest.raises(ValueError, match="inactive"):
        reader.deliver(mystery(reader, "conclusion.started", NODE0 + 200, spot, "fr_end"), 200)


def test_the_whisper_node_cannot_report_a_placement(
    gallery: Connection, ids: dict[str, str]
) -> None:
    visit = Visit(gallery, ids)
    wrong = visit.event("placement", NODE0 + 100, object=ids["whisper"], placement=str(uuid4()))
    with pytest.raises(ValueError, match="no visitor reader"):
        visit.deliver(wrong, 100)


def test_a_late_arrival_marks_a_wait_only_for_someone_not_already_listening(
    gallery: Connection, ids: dict[str, str]
) -> None:
    visit = Visit(gallery, ids)
    first = visit.journey
    second = visit.exhibit.check_out(str(uuid4()), ids["token_b"], visit.language, visit.at(50))
    visit.health(NODE0 + 50, 50)
    assert visit.lease(NODE0 + 50, 50) is not None
    playback = str(uuid4())
    assert visit.deliver(visit.whisper(playback, NODE0 + 100), 100) == "accepted"
    with pytest.raises(ValueError, match="already listening"):
        visit.deliver(visit.whisper(playback, NODE0 + 200, "playback.late_arrival"), 200)
    visit.journey = second
    with pytest.raises(ValueError, match="not eligible at playback start"):
        visit.deliver(visit.whisper(playback, NODE0 + 250, "whisper.heard"), 250)
    assert (
        visit.deliver(visit.whisper(playback, NODE0 + 300, "playback.late_arrival"), 300)
        == "accepted"
    )
    visit.journey = first
    assert gallery.execute("SELECT waited FROM playback_fact").fetchone()[0] == 1
