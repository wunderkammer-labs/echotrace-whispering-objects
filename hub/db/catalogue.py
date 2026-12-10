CATALOGUE = """
CREATE TABLE asset (
    digest TEXT PRIMARY KEY CHECK(length(digest) = 64 AND digest NOT GLOB '*[^0-9a-f]*'),
    size_bytes INTEGER NOT NULL CHECK(size_bytes >= 0),
    media_type TEXT NOT NULL,
    created_ms INTEGER NOT NULL
) STRICT;
CREATE TABLE story (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL CHECK(length(trim(name)) > 0),
    live_since_ms INTEGER,
    completion_mode TEXT NOT NULL DEFAULT 'every' CHECK(completion_mode IN ('every','count','set')),
    completion_count INTEGER,
    main_language_id TEXT,
    FOREIGN KEY(id, main_language_id) REFERENCES language(story_id, id),
    CHECK((completion_mode = 'count') = (completion_count IS NOT NULL)),
    CHECK(completion_count IS NULL OR completion_count > 0)
) STRICT;
CREATE TABLE language (
    id TEXT PRIMARY KEY,
    story_id TEXT NOT NULL REFERENCES story(id) ON DELETE CASCADE,
    tag TEXT COLLATE NOCASE,
    name TEXT NOT NULL CHECK(length(trim(name)) > 0),
    native_name TEXT,
    direction TEXT NOT NULL DEFAULT 'ltr' CHECK(direction IN ('ltr','rtl')),
    published INTEGER NOT NULL DEFAULT 0 CHECK(published IN (0,1)),
    UNIQUE(story_id,id), UNIQUE(story_id,tag)
) STRICT;
CREATE TRIGGER main_language_must_be_published
BEFORE UPDATE OF main_language_id ON story
WHEN NEW.main_language_id IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM language WHERE story_id=NEW.id AND id=NEW.main_language_id AND published=1
)
BEGIN
    SELECT raise(ABORT,'Main language must be published');
END;
CREATE TRIGGER main_language_cannot_be_withdrawn
BEFORE UPDATE OF published ON language
WHEN NEW.published=0 AND EXISTS (SELECT 1 FROM story WHERE main_language_id=OLD.id)
BEGIN
    SELECT raise(ABORT,'Main language must stay published');
END;
CREATE TABLE object (
    id TEXT PRIMARY KEY,
    story_id TEXT NOT NULL REFERENCES story(id) ON DELETE CASCADE,
    public_id TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL CHECK(role IN ('whisper','mystery')),
    name TEXT NOT NULL CHECK(length(trim(name)) > 0),
    location TEXT NOT NULL DEFAULT '',
    position INTEGER NOT NULL CHECK(position >= 0),
    added_ms INTEGER NOT NULL,
    removed_ms INTEGER,
    UNIQUE(story_id,id)
) STRICT;
CREATE UNIQUE INDEX object_live_order ON object(story_id, position) WHERE removed_ms IS NULL;
CREATE UNIQUE INDEX one_mystery_per_story ON object(story_id)
    WHERE role='mystery' AND removed_ms IS NULL;
CREATE TABLE required_object (
    story_id TEXT NOT NULL,
    object_id TEXT NOT NULL,
    PRIMARY KEY(story_id, object_id),
    FOREIGN KEY(story_id, object_id) REFERENCES object(story_id, id) ON DELETE CASCADE
) STRICT;
CREATE TABLE object_defaults (
    id INTEGER PRIMARY KEY CHECK(id=1),
    notice_mm INTEGER NOT NULL CHECK(notice_mm BETWEEN 1000 AND 10000),
    lean_mm INTEGER NOT NULL CHECK(lean_mm BETWEEN 300 AND 4000),
    listen_mm INTEGER NOT NULL CHECK(listen_mm >= 100),
    volume INTEGER CHECK(volume BETWEEN 0 AND 100),
    light INTEGER NOT NULL CHECK(light IN (0,1)),
    CHECK(notice_mm > lean_mm AND lean_mm > listen_mm)
) STRICT;
INSERT INTO object_defaults VALUES(1,3000,1200,700,NULL,1);
CREATE TABLE object_override (
    object_id TEXT PRIMARY KEY REFERENCES object(id) ON DELETE CASCADE,
    notice_mm INTEGER CHECK(notice_mm BETWEEN 1000 AND 10000),
    lean_mm INTEGER CHECK(lean_mm BETWEEN 300 AND 4000),
    listen_mm INTEGER CHECK(listen_mm >= 100),
    volume INTEGER CHECK(volume BETWEEN 0 AND 100),
    light INTEGER CHECK(light IN (0,1)),
    CHECK((notice_mm IS NULL)=(lean_mm IS NULL) AND (lean_mm IS NULL)=(listen_mm IS NULL)),
    CHECK(notice_mm > lean_mm AND lean_mm > listen_mm)
) STRICT;
CREATE TABLE content_revision (
    id TEXT PRIMARY KEY,
    story_id TEXT NOT NULL,
    object_id TEXT NOT NULL,
    language_id TEXT NOT NULL,
    purpose TEXT NOT NULL CHECK(purpose IN ('whisper','prompt','general','conclusion')),
    audio_digest TEXT REFERENCES asset(digest),
    transcript_digest TEXT REFERENCES asset(digest),
    murmur_digest TEXT REFERENCES asset(digest),
    saved_ms INTEGER NOT NULL,
    current INTEGER NOT NULL CHECK(current IN (0,1)),
    FOREIGN KEY(story_id,object_id) REFERENCES object(story_id,id) ON DELETE CASCADE,
    FOREIGN KEY(story_id,language_id) REFERENCES language(story_id,id) ON DELETE CASCADE,
    CHECK(audio_digest IS NOT NULL OR transcript_digest IS NOT NULL)
) STRICT;
CREATE UNIQUE INDEX current_content
    ON content_revision(object_id,language_id,purpose) WHERE current=1;
CREATE TABLE object_picture (
    object_id TEXT PRIMARY KEY REFERENCES object(id) ON DELETE CASCADE,
    asset_digest TEXT NOT NULL REFERENCES asset(digest),
    description TEXT
) STRICT;
CREATE TABLE card_preferences (
    story_id TEXT PRIMARY KEY REFERENCES story(id) ON DELETE CASCADE,
    language_id TEXT,
    template TEXT NOT NULL DEFAULT 'A' CHECK(template IN ('A','B','C')),
    print_revision INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY(story_id,language_id) REFERENCES language(story_id,id)
) STRICT;
CREATE TABLE card_state (
    object_id TEXT PRIMARY KEY REFERENCES object(id) ON DELETE CASCADE,
    heading TEXT,
    print_revision INTEGER NOT NULL DEFAULT 0,
    printed_revision INTEGER
) STRICT;
CREATE TABLE earlier_story (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    live_since_ms INTEGER,
    retired_ms INTEGER NOT NULL,
    pdf_digest TEXT NOT NULL REFERENCES asset(digest),
    csv_digest TEXT NOT NULL REFERENCES asset(digest)
) STRICT;
"""
