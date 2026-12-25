INCIDENTS = """
CREATE TABLE diagnostic_record (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    boot TEXT NOT NULL,
    seq INTEGER NOT NULL CHECK(seq > 0),
    occurred_ms INTEGER NOT NULL,
    last_ms INTEGER NOT NULL,
    received_ms INTEGER NOT NULL,
    time_certain INTEGER NOT NULL CHECK(time_certain IN (0,1)),
    level TEXT NOT NULL CHECK(level IN ('Information','Warning','Error')),
    component TEXT NOT NULL,
    event TEXT NOT NULL,
    outcome TEXT NOT NULL,
    reason TEXT NOT NULL,
    attempt TEXT NOT NULL,
    count INTEGER NOT NULL CHECK(count > 0),
    context TEXT NOT NULL CHECK(json_valid(context)),
    detail TEXT NOT NULL,
    UNIQUE(source,boot,seq)
) STRICT;
CREATE INDEX diagnostic_record_occurred ON diagnostic_record(occurred_ms);
CREATE INDEX diagnostic_record_received ON diagnostic_record(received_ms);
CREATE TABLE diagnostic_session (
    component TEXT PRIMARY KEY,
    boot TEXT NOT NULL,
    started_ms INTEGER NOT NULL,
    stopped INTEGER NOT NULL CHECK(stopped IN (0,1))
) STRICT;
CREATE TABLE system_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    node_id TEXT NOT NULL,
    cursor TEXT NOT NULL,
    boot TEXT NOT NULL,
    occurred_ms INTEGER NOT NULL,
    received_ms INTEGER NOT NULL,
    time_certain INTEGER NOT NULL CHECK(time_certain IN (0,1)),
    priority INTEGER NOT NULL CHECK(priority BETWEEN 0 AND 7),
    unit TEXT NOT NULL,
    identifier TEXT NOT NULL,
    pid TEXT NOT NULL,
    message TEXT NOT NULL,
    UNIQUE(node_id,cursor)
) STRICT;
CREATE INDEX system_log_occurred ON system_log(occurred_ms);
CREATE INDEX system_log_received ON system_log(received_ms);
CREATE TABLE device_snapshot (
    node_id TEXT NOT NULL,
    name TEXT NOT NULL,
    part INTEGER NOT NULL CHECK(part >= 0),
    parts INTEGER NOT NULL CHECK(parts > part),
    collected_ms INTEGER NOT NULL,
    received_ms INTEGER NOT NULL,
    content TEXT NOT NULL,
    PRIMARY KEY(node_id,name,part)
) STRICT;
"""
