from dataclasses import asdict, replace
from sqlite3 import Connection
from uuid import uuid4

import pytest

from hub.services.event_sink import EventSink
from hub.services.exhibit import Exhibit
from hub.services.registry import Registry
from hub.services.time import Moment
from hub.services.visits import installation
from shared.mqtt_topics import message


def test_retries_and_language_withdrawal_preserve_actual_credit(
    gallery: Connection,
    ids: dict[str, str],
) -> None:
    hub_boot, node_boot, nonce = (str(uuid4()) for _ in range(3))
    then = Moment(1_780_000_000_000, 1000, hub_boot, True)
    later = Moment(1_780_000_001_000, 2000, hub_boot, True)
    exhibit = Exhibit(gallery)
    exhibit.open("open", then)
    journey = exhibit.check_out("checkout", ids["token_a"], ids["fr"], then)
    registry = Registry(gallery, hub_boot)
    hi = message(
        "n1",
        node_boot,
        1,
        "hello",
        None,
        {
            "nonce": nonce,
            "versions": [1],
            "clock_ms": 100,
            "release": "2.0.0",
        },
    )
    scope = {
        **asdict(registry.hello(hi, then)),
        "journey": journey,
        "story": ids["story"],
        "generation": 1,
        "gate_rev": installation(gallery)["gate_rev"],
    }
    playback = {
        "object": ids["whisper"],
        "playback": str(uuid4()),
        "language": ids["fr"],
        "version": ids["fr_audio"],
        "occurrence_ms": 100,
    }
    sink = EventSink(gallery, registry)
    start = message("n1", node_boot, 1, "playback.started", scope, playback)
    with pytest.raises(ValueError, match="no matching playback permission"):
        sink.accept(start, then, True)
    epochs = {
        key: installation(gallery)[key]
        for key in (
            "gate_rev",
            "settings_epoch",
            "content_epoch",
            "eligibility_epoch",
        )
    }
    registry.update(message("n1", node_boot, 2, "applied", scope, epochs), then)
    reply = registry.lease(
        message(
            "n1",
            node_boot,
            3,
            "lease.request",
            scope,
            {
                **epochs,
                "nonce": str(uuid4()),
                "sent_ms": 100,
            },
        ),
        then,
        True,
    )
    assert reply and reply["valid_ms"] == 5000
    assert sink.accept(start, then, True) == "accepted"
    assert sink.accept(start, later, True) == "duplicate"
    exhibit.withdraw_language(ids["fr"])
    assert gallery.execute("SELECT language_id FROM active_visit").fetchone()[0] == ids["en"]
    assert gallery.execute("SELECT checkout_language_id FROM journey").fetchone()[0] == ids["fr"]
    stale = message(
        "n1",
        node_boot,
        2,
        "playback.started",
        scope,
        {**playback, "playback": str(uuid4())},
    )
    with pytest.raises(ValueError, match="language is stale"):
        sink.accept(stale, later, True)
    heard = message("n1", node_boot, 2, "whisper.heard", scope, playback)
    assert sink.accept(heard, later, True) == "accepted"
    assert sink.accept(heard, later, True) == "duplicate"
    assert gallery.execute("SELECT count(*) FROM journey_step").fetchone()[0] == 1
    assert (
        gallery.execute(
            "SELECT language_id FROM report_event WHERE kind='whisper.heard'"
        ).fetchone()[0]
        == ids["fr"]
    )
    exhibit.release("checkin", ids["token_a"], "checkin", later)
    exhibit.check_out("new", ids["token_a"], ids["en"], later)
    good_count = gallery.execute("SELECT count(*) FROM report_event").fetchone()[0]
    with pytest.raises(ValueError, match="No matching"):
        sink.accept(replace(heard, seq=3, id=str(uuid4())), later, True)
    assert gallery.execute("SELECT count(*) FROM report_event").fetchone()[0] == good_count
