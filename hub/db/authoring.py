AUTHORING = """
ALTER TABLE object ADD COLUMN catalogue_number TEXT;
ALTER TABLE object ADD COLUMN revision INTEGER NOT NULL DEFAULT 0;
ALTER TABLE content_revision ADD COLUMN audio_name TEXT;
ALTER TABLE content_revision ADD COLUMN audio_ms INTEGER
CHECK(audio_ms IS NULL OR (audio_ms > 0 AND audio_ms <= 1800000));
ALTER TABLE object_picture ADD COLUMN width_px INTEGER CHECK(width_px IS NULL OR width_px > 0);
ALTER TABLE object_picture ADD COLUMN height_px INTEGER CHECK(height_px IS NULL OR height_px > 0);
ALTER TABLE object_picture ADD COLUMN phone_digest TEXT REFERENCES asset(digest);
ALTER TABLE object_picture ADD COLUMN name TEXT;
CREATE TABLE staged_asset (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES staff_account(id) ON DELETE CASCADE,
    form_key TEXT NOT NULL,
    purpose TEXT NOT NULL CHECK(purpose IN ('audio','transcript','picture')),
    digest TEXT NOT NULL REFERENCES asset(digest),
    name TEXT,
    size_bytes INTEGER NOT NULL CHECK(size_bytes >= 0),
    media_type TEXT NOT NULL,
    created_ms INTEGER NOT NULL,
    expires_ms INTEGER NOT NULL
) STRICT;
CREATE INDEX staged_asset_expiry ON staged_asset(expires_ms);
"""


def canonicalize_ids(
    table: str, references: tuple[tuple[str, str], ...],
    documents: tuple[tuple[str, str, str], ...] = (),
) -> str:
    updates = "\n".join(
        f"UPDATE {name} SET {column}=(SELECT new_id FROM converted WHERE old_id={column})"
        f" WHERE {column} IN (SELECT old_id FROM converted);"
        for name, column in references
    )
    json_updates = "\n".join(
        f"UPDATE {name} SET {column}=json_set({column}, '{key}',"
        f" (SELECT new_id FROM converted WHERE old_id=json_extract({column}, '{key}')))"
        f" WHERE CASE WHEN json_valid({column}) THEN json_extract({column}, '{key}') END"
        " IN (SELECT old_id FROM converted);"
        for name, column, key in documents
    )
    return f"""
CREATE TEMP TABLE converted (old_id TEXT PRIMARY KEY, new_id TEXT NOT NULL);
INSERT INTO converted
SELECT id, substr(id,1,8)||'-'||substr(id,9,4)||'-'||substr(id,13,4)||'-'||
       substr(id,17,4)||'-'||substr(id,21)
FROM {table}
WHERE length(id)=32 AND id NOT GLOB '*[^0-9a-f]*';
{updates}
{json_updates}
UPDATE {table} SET id=(SELECT new_id FROM converted WHERE old_id={table}.id)
WHERE id IN (SELECT old_id FROM converted);
DROP TABLE converted;
"""


AUTHORING_IDS = "PRAGMA defer_foreign_keys = ON;\n" + canonicalize_ids(
    "object",
    (
        ("object_node", "object_id"), ("required_object", "object_id"),
        ("content_revision", "object_id"), ("object_picture", "object_id"),
        ("object_override", "object_id"), ("card_state", "object_id"),
        ("object_check", "object_id"), ("staff_test", "object_id"),
        ("journey_object", "object_id"), ("playback_fact", "object_id"),
        ("report_event", "object_id"), ("journey_step", "object_id"),
        ("placement_fact", "prompt_object_id"), ("placement_missing", "object_id"),
        ("issue_fact", "object_id"), ("token", "last_seen_object_id"),
        ("pairing_attempt", "object_id"), ("pending_tag", "object_id"),
    ),
    (
        ("activity_log", "details", "$.object"), ("device_log", "details", "$.object"),
        ("publish_outbox", "payload", "$.body.object"),
    ),
) + canonicalize_ids(
    "content_revision",
    (("placement_fact", "selected_revision_id"), ("playback_fact", "revision_id")),
    (("publish_outbox", "payload", "$.body.revision"),),
)

AUTHORING_IDS += """
UPDATE staff_operation SET result =
    substr(result,1,8)||'-'||substr(result,9,4)||'-'||substr(result,13,4)||'-'||
    substr(result,17,4)||'-'||substr(result,21)
WHERE kind='object_create' AND length(result)=32 AND result NOT GLOB '*[^0-9a-f]*';
UPDATE active_issue SET key =
    substr(key,1,length(key)-32)||(SELECT object_id FROM issue_fact WHERE id=active_issue.fact_id)
WHERE substr(key,-32) NOT GLOB '*[^0-9a-f]*' AND length(key)>32
    AND substr(key,-33,1)='/'
    AND fact_id IN (SELECT id FROM issue_fact WHERE object_id IS NOT NULL);
"""


ASSET_CLEANUP = """
CREATE TABLE released_asset (
    digest TEXT PRIMARY KEY
) STRICT;
CREATE TRIGGER queue_released_asset AFTER DELETE ON asset
BEGIN
    INSERT OR IGNORE INTO released_asset VALUES (OLD.digest);
END;
ALTER TABLE staged_asset ADD COLUMN phone_digest TEXT REFERENCES asset(digest);
ALTER TABLE staged_asset ADD COLUMN width_px INTEGER;
ALTER TABLE staged_asset ADD COLUMN height_px INTEGER;
ALTER TABLE staged_asset ADD COLUMN murmur_digest TEXT REFERENCES asset(digest);
ALTER TABLE staged_asset ADD COLUMN duration_ms INTEGER;
"""


RETIRED_LINKS = """
CREATE TABLE retired_link (public_id TEXT PRIMARY KEY) STRICT;
"""
