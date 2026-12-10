from hub.db.store import MIGRATIONS, Migration

SUBTITLES = """
ALTER TABLE story ADD COLUMN subtitle TEXT NOT NULL DEFAULT '';
CREATE INDEX story_by_subtitle ON story(subtitle);
"""
NEXT = (*MIGRATIONS, Migration(MIGRATIONS[-1].version + 1, SUBTITLES))
