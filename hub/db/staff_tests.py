STAFF_TEST_QUEUE = """
CREATE TABLE staff_test (
    id TEXT PRIMARY KEY,
    object_id TEXT NOT NULL REFERENCES object(id) ON DELETE CASCADE,
    requested_wall_ms INTEGER NOT NULL,
    requested_by TEXT REFERENCES staff_account(id) ON DELETE SET NULL,
    dispatched_wall_ms INTEGER,
    check_id TEXT REFERENCES object_check(id)
) STRICT;
CREATE INDEX staff_test_pending ON staff_test(requested_wall_ms)
WHERE dispatched_wall_ms IS NULL;
"""


STAFF_TEST_INTENT = """
ALTER TABLE staff_test ADD COLUMN intent TEXT NOT NULL DEFAULT 'audible'
    CHECK(intent IN ('audible', 'readiness'));
"""
