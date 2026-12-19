REPORT_TABLES = (
    "journey", "journey_object", "journey_step", "playback_fact", "playback_listener",
    "placement_fact", "placement_missing", "issue_fact", "exhibit_session",
)

ARCHIVE_REVISION = """
ALTER TABLE installation ADD COLUMN report_revision INTEGER NOT NULL DEFAULT 0;
"""

ARCHIVE_REVISION += "\n".join(
    f"""
CREATE TRIGGER report_revision_{table}_{action.lower()}
AFTER {action} ON {table}
BEGIN
    UPDATE installation SET report_revision=report_revision+1 WHERE id=1;
END;
"""
    for table in REPORT_TABLES
    for action in ("INSERT", "UPDATE", "DELETE")
)
