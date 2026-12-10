import sqlite3

import pytest

from hub.services.enrolment import enrol, revoke, revoked_nodes


def test_enrolment_requires_explicit_reauthorisation_after_revocation(
    gallery: sqlite3.Connection,
) -> None:
    enrol(gallery, "node-02", "whisper", "2.0.0", "credential-2")
    with pytest.raises(ValueError, match="already enrolled"):
        enrol(gallery, "node-02", "whisper", "2.0.0", "credential-2")

    revoke(gallery, "node-02")
    assert revoked_nodes(gallery) == ["node-02"]
    with pytest.raises(ValueError, match="re-enrolment"):
        enrol(gallery, "node-02", "whisper", "2.0.0", "credential-2")

    enrol(gallery, "node-02", "whisper", "2.0.0", "credential-2", reauthorised=True)
    assert revoked_nodes(gallery) == []
    with pytest.raises(ValueError, match="Invalid node enrolment"):
        enrol(gallery, "hub", "whisper", "2.0.0", "credential-hub")
    with pytest.raises(ValueError, match="Invalid node enrolment"):
        enrol(gallery, "node-03", "visitor", "2.0.0", "credential-3")


def test_revocation_clears_live_state_and_expires_checks(
    gallery: sqlite3.Connection,
    ids: dict[str, str],
) -> None:
    gallery.execute(
        "INSERT INTO node_state(node_id,boot,connection,hub_boot,release,protocol,"
        "anchor_node_ms,anchor_hub_ms,sync_node_ms,sync_hub_ms,hello_seq)"
        " VALUES ('n1','b','c','h','2.0.0',1,0,0,0,0,0)"
    )
    gallery.execute(
        "INSERT INTO object_check(id,node_id,object_id,hub_boot,scope,batch_id,"
        "purpose,deadline_ms,state)"
        " VALUES ('check-1','n1',?,'h','s','b','readiness',0,'pending')",
        (ids["whisper"],),
    )
    revoke(gallery, "n1")
    assert gallery.execute("SELECT COUNT(*) FROM node_state").fetchone()[0] == 0
    state = gallery.execute("SELECT state FROM object_check WHERE id='check-1'").fetchone()[0]
    assert state == "expired"
    assert revoked_nodes(gallery) == ["n1"]
