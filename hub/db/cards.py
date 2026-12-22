CARD_PRINT_STATE = """
ALTER TABLE card_state ADD COLUMN printed_fingerprint TEXT;
ALTER TABLE card_state DROP COLUMN print_revision;
ALTER TABLE card_state DROP COLUMN printed_revision;
ALTER TABLE card_preferences DROP COLUMN print_revision;
"""


CARD_LANGUAGE_COPY = """
CREATE TABLE card_language_copy (
    language_id TEXT PRIMARY KEY REFERENCES language(id) ON DELETE CASCADE,
    whisper_heading TEXT NOT NULL CHECK(length(whisper_heading) BETWEEN 1 AND 28),
    mystery_heading TEXT NOT NULL CHECK(length(mystery_heading) BETWEEN 1 AND 28),
    wifi_instructions TEXT NOT NULL CHECK(length(wifi_instructions) BETWEEN 1 AND 300)
) STRICT;
"""


CARD_LANGUAGE_HEADINGS = """
CREATE TABLE card_language_heading (
    object_id TEXT NOT NULL REFERENCES object(id) ON DELETE CASCADE,
    language_id TEXT NOT NULL REFERENCES language(id) ON DELETE CASCADE,
    heading TEXT NOT NULL CHECK(length(heading) BETWEEN 1 AND 28),
    PRIMARY KEY (object_id, language_id)
) STRICT;
"""


CARD_PAGE_LINES = """
ALTER TABLE card_language_copy ADD COLUMN reading_line TEXT
    CHECK(reading_line IS NULL OR length(reading_line) BETWEEN 1 AND 80);
ALTER TABLE card_language_copy ADD COLUMN place_token_line TEXT
    CHECK(place_token_line IS NULL OR length(place_token_line) BETWEEN 1 AND 80);
"""
