ROUTINES = """
CREATE TABLE routine_runtime (
    id INTEGER PRIMARY KEY CHECK(id=1),
    boot TEXT NOT NULL,
    tick_ms INTEGER NOT NULL,
    clock_recovery INTEGER NOT NULL CHECK(clock_recovery IN (0,1))
) STRICT;
CREATE TABLE routine_batch (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK(kind IN ('open','close')),
    account_id TEXT NOT NULL REFERENCES staff_account(id) ON DELETE CASCADE,
    staff_session TEXT NOT NULL REFERENCES staff_session(digest) ON DELETE CASCADE,
    story_id TEXT REFERENCES story(id) ON DELETE CASCADE,
    gate_rev INTEGER NOT NULL,
    settings_epoch INTEGER NOT NULL,
    content_epoch INTEGER NOT NULL,
    exhibit_session TEXT REFERENCES exhibit_session(id) ON DELETE CASCADE,
    boot TEXT NOT NULL,
    start_ms INTEGER NOT NULL,
    deadline_ms INTEGER NOT NULL,
    completed_ms INTEGER
) STRICT;
CREATE UNIQUE INDEX one_routine_per_session ON routine_batch(staff_session,kind);
CREATE TABLE routine_object (
    batch_id TEXT NOT NULL REFERENCES routine_batch(id) ON DELETE CASCADE,
    object_id TEXT NOT NULL REFERENCES object(id) ON DELETE CASCADE,
    node_id TEXT REFERENCES node(id),
    check_id TEXT REFERENCES object_check(id) ON DELETE SET NULL,
    covered INTEGER NOT NULL DEFAULT 0 CHECK(covered IN (0,1)),
    PRIMARY KEY(batch_id,object_id)
) STRICT;
CREATE TABLE gallery_coverage (
    object_id TEXT PRIMARY KEY REFERENCES object(id) ON DELETE CASCADE,
    session_id TEXT NOT NULL REFERENCES exhibit_session(id) ON DELETE CASCADE,
    node_id TEXT NOT NULL REFERENCES node(id) ON DELETE CASCADE,
    connection TEXT NOT NULL,
    hub_boot TEXT NOT NULL,
    observed_ms INTEGER NOT NULL
) STRICT;
CREATE TABLE gallery_sighting (
    object_id TEXT NOT NULL REFERENCES gallery_coverage(object_id) ON DELETE CASCADE,
    journey_id TEXT NOT NULL REFERENCES active_visit(journey_id) ON DELETE CASCADE,
    generation INTEGER NOT NULL,
    observed_ms INTEGER NOT NULL,
    PRIMARY KEY(object_id,journey_id)
) STRICT;
"""
