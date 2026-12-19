MYSTERY = """
ALTER TABLE placement_fact ADD COLUMN selected_revision_id TEXT REFERENCES content_revision(id);
ALTER TABLE placement_fact ADD COLUMN selected_kind TEXT
CHECK(selected_kind IN ('prompt','conclusion'));
ALTER TABLE placement_fact ADD COLUMN selected_language_id TEXT REFERENCES language(id);
ALTER TABLE placement_fact ADD COLUMN instructed_ms INTEGER;
"""

PLACEMENT_PLAYBACK = """
ALTER TABLE placement_fact ADD COLUMN playback_id TEXT REFERENCES playback_fact(id);
CREATE UNIQUE INDEX one_placement_per_playback ON placement_fact(playback_id);
CREATE INDEX active_placements ON placement_fact(node_id) WHERE removed_ms IS NULL;
UPDATE placement_fact SET selected_revision_id=NULL WHERE removed_ms IS NOT NULL;
CREATE TRIGGER finish_private_playback AFTER UPDATE OF removed_ms ON placement_fact
WHEN OLD.removed_ms IS NULL AND NEW.removed_ms IS NOT NULL
BEGIN
    UPDATE playback_fact SET ended_ms=NEW.removed_ms WHERE id=NEW.playback_id AND ended_ms IS NULL;
    UPDATE placement_fact SET selected_revision_id=NULL WHERE id=NEW.id;
END;
"""
