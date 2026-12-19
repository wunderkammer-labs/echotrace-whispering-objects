STORY_REVISION = """
ALTER TABLE story ADD COLUMN revision INTEGER NOT NULL DEFAULT 1;
CREATE TRIGGER story_revision_story
AFTER UPDATE OF name, completion_mode, completion_count, main_language_id, live_since_ms ON story
BEGIN
    UPDATE story SET revision=revision+1 WHERE id=OLD.id;
END;
CREATE TRIGGER story_revision_object_insert
AFTER INSERT ON object
BEGIN
    UPDATE story SET revision=revision+1 WHERE id=NEW.story_id;
END;
CREATE TRIGGER story_revision_object_update
AFTER UPDATE ON object
BEGIN
    UPDATE story SET revision=revision+1 WHERE id=NEW.story_id;
END;
CREATE TRIGGER story_revision_object_delete
AFTER DELETE ON object
BEGIN
    UPDATE story SET revision=revision+1 WHERE id=OLD.story_id;
END;
CREATE TRIGGER story_revision_language_insert
AFTER INSERT ON language
BEGIN
    UPDATE story SET revision=revision+1 WHERE id=NEW.story_id;
END;
CREATE TRIGGER story_revision_language_update
AFTER UPDATE ON language
BEGIN
    UPDATE story SET revision=revision+1 WHERE id=NEW.story_id;
END;
CREATE TRIGGER story_revision_language_delete
AFTER DELETE ON language
BEGIN
    UPDATE story SET revision=revision+1 WHERE id=OLD.story_id;
END;
CREATE TRIGGER story_revision_content_insert
AFTER INSERT ON content_revision
BEGIN
    UPDATE story SET revision=revision+1 WHERE id=NEW.story_id;
END;
CREATE TRIGGER story_revision_content_update
AFTER UPDATE ON content_revision
BEGIN
    UPDATE story SET revision=revision+1 WHERE id=NEW.story_id;
END;
CREATE TRIGGER story_revision_content_delete
AFTER DELETE ON content_revision
BEGIN
    UPDATE story SET revision=revision+1 WHERE id=OLD.story_id;
END;
CREATE TRIGGER story_revision_picture_insert
AFTER INSERT ON object_picture
BEGIN
    UPDATE story SET revision=revision+1
    WHERE id=(SELECT story_id FROM object WHERE id=NEW.object_id);
END;
CREATE TRIGGER story_revision_picture_update
AFTER UPDATE ON object_picture
BEGIN
    UPDATE story SET revision=revision+1
    WHERE id=(SELECT story_id FROM object WHERE id=NEW.object_id);
END;
CREATE TRIGGER story_revision_picture_delete
AFTER DELETE ON object_picture
BEGIN
    UPDATE story SET revision=revision+1
    WHERE id=(SELECT story_id FROM object WHERE id=OLD.object_id);
END;
CREATE TRIGGER story_revision_override_insert
AFTER INSERT ON object_override
BEGIN
    UPDATE story SET revision=revision+1
    WHERE id=(SELECT story_id FROM object WHERE id=NEW.object_id);
END;
CREATE TRIGGER story_revision_override_update
AFTER UPDATE ON object_override
BEGIN
    UPDATE story SET revision=revision+1
    WHERE id=(SELECT story_id FROM object WHERE id=NEW.object_id);
END;
CREATE TRIGGER story_revision_override_delete
AFTER DELETE ON object_override
BEGIN
    UPDATE story SET revision=revision+1
    WHERE id=(SELECT story_id FROM object WHERE id=OLD.object_id);
END;
CREATE TRIGGER story_revision_node_insert
AFTER INSERT ON object_node
BEGIN
    UPDATE story SET revision=revision+1
    WHERE id=(SELECT story_id FROM object WHERE id=NEW.object_id);
END;
CREATE TRIGGER story_revision_node_update
AFTER UPDATE ON object_node
BEGIN
    UPDATE story SET revision=revision+1
    WHERE id=(SELECT story_id FROM object WHERE id=NEW.object_id);
END;
CREATE TRIGGER story_revision_node_delete
AFTER DELETE ON object_node
BEGIN
    UPDATE story SET revision=revision+1
    WHERE id=(SELECT story_id FROM object WHERE id=OLD.object_id);
END;
CREATE TRIGGER story_revision_required_insert
AFTER INSERT ON required_object
BEGIN
    UPDATE story SET revision=revision+1 WHERE id=NEW.story_id;
END;
CREATE TRIGGER story_revision_required_delete
AFTER DELETE ON required_object
BEGIN
    UPDATE story SET revision=revision+1 WHERE id=OLD.story_id;
END;
"""
