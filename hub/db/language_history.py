LANGUAGE_HISTORY = """
ALTER TABLE language ADD COLUMN removed_ms INTEGER;
CREATE TRIGGER retired_language_stays_unpublished
BEFORE UPDATE ON language
WHEN NEW.removed_ms IS NOT NULL AND NEW.published=1
BEGIN
    SELECT raise(ABORT,'A removed language cannot be published');
END;
"""
