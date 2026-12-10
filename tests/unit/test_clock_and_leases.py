from sqlite3 import Connection
from uuid import uuid4

import pytest

from hub.services.clock_recovery import ClockRecovery
from hub.services.exhibit import Exhibit
from hub.services.time import Moment
from nodes.lease import PlaybackLease
from shared.mqtt_topics import Scope


def test_grant_lifetime_is_measured_from_challenge_and_cannot_be_replayed() -> None:
    scope = Scope(*(str(uuid4()) for _ in range(3)))
    node = PlaybackLease()
    node.sync(scope, 6, 20)
    challenge = node.request(1000)
    answer = {**challenge, "valid_ms": 5000}
    assert node.accept(scope, answer, 4500)
    assert not node.accept(scope, answer, 4900)
    assert node.can_start(5999)
    node.disconnect()
    assert not node.can_start(5999)
    assert node.may_continue(5999)
    assert not node.may_continue(6000)


def test_new_eligibility_blocks_new_play_but_keeps_pinned_listening_until_fenced() -> None:
    scope = Scope(*(str(uuid4()) for _ in range(3)))
    node = PlaybackLease()
    node.sync(scope, 6, 20)
    reply = {**node.request(1000), "valid_ms": 5000}
    assert node.accept(scope, reply, 1100)
    node.sync(scope, 6, 21)
    assert not node.can_start(1200)
    assert node.may_continue(1200)
    node.revoke(7, 21)
    assert not node.may_continue(1300)


def test_clock_recovery_is_bounded_and_single_use(gallery: Connection) -> None:
    now = Moment(1_780_000_000_000, 1200, "session", False)
    exhibit = Exhibit(gallery, clock_recovery=True)
    values: list[int] = []
    recovery = ClockRecovery(exhibit, values.append, lambda: True, lambda: bool(values))
    first = recovery.initiate(now)
    with pytest.raises(ValueError, match="Unsupported"):
        recovery.handle({"nonce": first["nonce"], "action": "restore"}, now)
    with pytest.raises(ValueError, match="expired"):
        recovery.handle({"nonce": first["nonce"], "action": "status"}, now)
    second = recovery.initiate(now)
    request = {"nonce": second["nonce"], "action": "set_time", "utc_ms": now.wall_ms}
    assert recovery.handle(request, now) == {"verified": True}
    assert values == [now.wall_ms]
    assert not exhibit.clock_recovery
    assert gallery.execute("SELECT kind FROM activity_log").fetchone()[0] == "clock_recovered"
