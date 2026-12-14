PAIRING = """
CREATE TABLE beacon_sighting (
    beacon_id TEXT PRIMARY KEY,
    rssi INTEGER NOT NULL,
    battery_mv INTEGER,
    seen_wall_ms INTEGER NOT NULL,
    seen_mono_ms INTEGER NOT NULL
) STRICT;
CREATE TABLE pairing_attempt (
    id TEXT PRIMARY KEY,
    beacon_id TEXT,
    requested_wall_ms INTEGER NOT NULL,
    expires_wall_ms INTEGER NOT NULL,
    sent_wall_ms INTEGER,
    tag TEXT,
    object_id TEXT
) STRICT;
CREATE TABLE pending_tag (
    tag TEXT PRIMARY KEY,
    read_wall_ms INTEGER NOT NULL,
    object_id TEXT
) STRICT;
"""
