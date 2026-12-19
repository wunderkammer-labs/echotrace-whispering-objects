INSTALLATION = """
CREATE TABLE installation (
    id INTEGER PRIMARY KEY CHECK(id=1),
    installation_id TEXT NOT NULL UNIQUE,
    recovery_id TEXT NOT NULL,
    story_id TEXT REFERENCES story(id),
    is_open INTEGER NOT NULL DEFAULT 0 CHECK(is_open IN (0,1)),
    gate_rev INTEGER NOT NULL DEFAULT 0,
    settings_epoch INTEGER NOT NULL DEFAULT 0,
    content_epoch INTEGER NOT NULL DEFAULT 0,
    eligibility_epoch INTEGER NOT NULL DEFAULT 0,
    timezone TEXT NOT NULL DEFAULT 'UTC',
    clock_confirmed INTEGER NOT NULL DEFAULT 0 CHECK(clock_confirmed IN (0,1)),
    last_confirmed_ms INTEGER,
    confirmed_os_boot TEXT,
    wifi_name TEXT NOT NULL DEFAULT '',
    paper TEXT CHECK(paper IN ('Letter','A4')),
    logo_digest TEXT REFERENCES asset(digest),
    CHECK(is_open=0 OR story_id IS NOT NULL)
) STRICT;
CREATE TABLE exhibit_session (
    id TEXT PRIMARY KEY,
    story_id TEXT NOT NULL REFERENCES story(id) ON DELETE CASCADE,
    opened_ms INTEGER NOT NULL,
    closed_ms INTEGER,
    close_reason TEXT,
    CHECK(closed_ms IS NULL OR close_reason IS NOT NULL)
) STRICT;
CREATE UNIQUE INDEX one_open_session ON exhibit_session((1)) WHERE close_reason IS NULL;
CREATE INDEX exhibit_sessions_by_story ON exhibit_session(story_id,opened_ms);
CREATE TABLE node (
    id TEXT PRIMARY KEY,
    role TEXT NOT NULL CHECK(role IN ('whisper','mystery','combined')),
    expected_release TEXT NOT NULL,
    credential_id TEXT NOT NULL UNIQUE,
    revoked INTEGER NOT NULL DEFAULT 0 CHECK(revoked IN (0,1))
) STRICT;
CREATE TABLE object_node (
    object_id TEXT PRIMARY KEY REFERENCES object(id) ON DELETE CASCADE,
    node_id TEXT NOT NULL UNIQUE REFERENCES node(id)
) STRICT;
CREATE TABLE node_state (
    node_id TEXT PRIMARY KEY REFERENCES node(id) ON DELETE CASCADE,
    boot TEXT NOT NULL,
    connection TEXT NOT NULL,
    hub_boot TEXT NOT NULL,
    release TEXT NOT NULL,
    protocol INTEGER NOT NULL,
    anchor_node_ms INTEGER NOT NULL,
    anchor_hub_ms INTEGER NOT NULL,
    sync_node_ms INTEGER NOT NULL,
    sync_hub_ms INTEGER NOT NULL,
    hello_seq INTEGER NOT NULL,
    status_seq INTEGER NOT NULL DEFAULT 0,
    health_seq INTEGER NOT NULL DEFAULT 0,
    event_seq INTEGER NOT NULL DEFAULT 0,
    permit_from_ms INTEGER,
    permit_until_ms INTEGER,
    permit_gate INTEGER,
    seen_mono_ms INTEGER,
    seen_ms INTEGER,
    settings_epoch INTEGER,
    content_epoch INTEGER,
    gate_rev INTEGER,
    eligibility_epoch INTEGER,
    uptime_s INTEGER,
    temp_mc INTEGER,
    disk_free_bytes INTEGER,
    memory_used_bytes INTEGER,
    fault TEXT
) STRICT;
CREATE TABLE object_check (
    id TEXT PRIMARY KEY,
    node_id TEXT NOT NULL REFERENCES node(id),
    object_id TEXT NOT NULL REFERENCES object(id),
    hub_boot TEXT NOT NULL,
    scope TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    purpose TEXT NOT NULL CHECK(purpose IN ('readiness','audible')),
    deadline_ms INTEGER NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('pending','playing','ready','played','failed','expired'))
) STRICT;
CREATE INDEX pending_checks_by_node ON object_check(node_id,state);
CREATE TABLE staff_account (
    id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    full_name TEXT NOT NULL,
    email TEXT,
    role TEXT NOT NULL CHECK(role IN ('administrator','staff')),
    active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
    credential_hash TEXT NOT NULL,
    temporary_password INTEGER NOT NULL DEFAULT 0 CHECK(temporary_password IN (0,1)),
    revision INTEGER NOT NULL DEFAULT 0,
    theme TEXT NOT NULL DEFAULT 'default' CHECK(theme IN ('default','high_contrast')),
    last_login_ms INTEGER
) STRICT;
CREATE TABLE staff_session (
    digest TEXT PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES staff_account(id) ON DELETE CASCADE,
    revision INTEGER NOT NULL,
    last_activity_ms INTEGER NOT NULL,
    expires_ms INTEGER NOT NULL,
    persistent INTEGER NOT NULL CHECK(persistent IN (0,1)),
    csrf TEXT NOT NULL
) STRICT;
CREATE TABLE staff_operation (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    request_digest TEXT NOT NULL,
    result TEXT NOT NULL,
    boot TEXT NOT NULL,
    expires_mono_ms INTEGER NOT NULL
) STRICT;
CREATE TABLE activity_log (
    id INTEGER PRIMARY KEY,
    actor_id TEXT REFERENCES staff_account(id) ON DELETE SET NULL,
    occurred_ms INTEGER NOT NULL,
    kind TEXT NOT NULL,
    details TEXT NOT NULL
) STRICT;
CREATE TABLE audit_import (
    id TEXT PRIMARY KEY
) STRICT;
CREATE TABLE device_log (
    id INTEGER PRIMARY KEY,
    node_id TEXT REFERENCES node(id) ON DELETE SET NULL,
    occurred_ms INTEGER NOT NULL,
    kind TEXT NOT NULL,
    details TEXT NOT NULL
) STRICT;
CREATE INDEX activity_log_time ON activity_log(occurred_ms);
CREATE INDEX device_log_time ON device_log(occurred_ms);
CREATE TABLE token (
    id TEXT PRIMARY KEY,
    number TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'desk' CHECK(state IN ('desk','out','lost','retired')),
    generation INTEGER NOT NULL DEFAULT 0 CHECK(generation >= 0),
    reconcile INTEGER NOT NULL DEFAULT 0 CHECK(reconcile IN (0,1)),
    last_seen_ms INTEGER,
    battery TEXT CHECK(battery IN ('ok','low','very_low')),
    CHECK(reconcile=0 OR state='out')
) STRICT;
CREATE UNIQUE INDEX live_token_number ON token(number) WHERE state!='retired';
CREATE TABLE token_pairing (
    token_id TEXT PRIMARY KEY REFERENCES token(id) ON DELETE CASCADE,
    beacon_id TEXT NOT NULL UNIQUE,
    nfc_id TEXT NOT NULL UNIQUE
) STRICT;
"""

TOKEN_MIGRATION = """
ALTER TABLE token ADD COLUMN status_ms INTEGER;
ALTER TABLE token ADD COLUMN last_seen_object_id TEXT REFERENCES object(id);
"""
LOGO_NAME_MIGRATION = """
ALTER TABLE installation ADD COLUMN logo_name TEXT;
"""
