OBJECT_JOIN = """
CREATE TABLE object_join (
    id TEXT PRIMARY KEY,
    code_digest TEXT NOT NULL UNIQUE,
    hostname TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('whisper','mystery','combined')),
    release TEXT NOT NULL,
    request BLOB,
    state TEXT NOT NULL CHECK(state IN ('prepared','waiting','approved','denied','issued')),
    certificate TEXT
) STRICT;
CREATE UNIQUE INDEX live_object_join_name ON object_join(hostname)
WHERE state IN ('prepared','waiting','approved');
"""
