REPORTING = """
CREATE TABLE journey (
    id TEXT PRIMARY KEY,
    story_id TEXT NOT NULL REFERENCES story(id) ON DELETE CASCADE,
    checkout_language_id TEXT NOT NULL,
    checkout_language_name TEXT NOT NULL,
    checkout_ms INTEGER NOT NULL,
    checkout_day TEXT NOT NULL,
    checkout_hour INTEGER NOT NULL CHECK(checkout_hour BETWEEN 0 AND 23),
    timezone TEXT NOT NULL,
    offset_minutes INTEGER NOT NULL,
    checkout_boot TEXT NOT NULL,
    checkout_mono_ms INTEGER NOT NULL,
    checkout_confirmed INTEGER NOT NULL CHECK(checkout_confirmed IN (0,1)),
    result TEXT NOT NULL DEFAULT 'in_progress'
        CHECK(result IN ('in_progress','finished','did_not_finish')),
    first_whisper_ms INTEGER,
    first_whisper_boot TEXT,
    first_whisper_mono_ms INTEGER,
    first_whisper_confirmed INTEGER CHECK(first_whisper_confirmed IN (0,1)),
    conclusion_ms INTEGER,
    observed_end_ms INTEGER,
    administrative_end_ms INTEGER,
    end_reason TEXT,
    duration_ms INTEGER CHECK(duration_ms >= 0),
    listening_ms INTEGER CHECK(listening_ms >= 0),
    FOREIGN KEY(story_id,checkout_language_id) REFERENCES language(story_id,id),
    CHECK((result='finished')=(conclusion_ms IS NOT NULL))
) STRICT;
CREATE INDEX journeys_in_range
    ON journey(story_id,checkout_ms,checkout_language_id,result);
CREATE TABLE active_visit (
    token_id TEXT PRIMARY KEY REFERENCES token(id),
    journey_id TEXT NOT NULL UNIQUE REFERENCES journey(id) ON DELETE CASCADE,
    generation INTEGER NOT NULL,
    language_id TEXT NOT NULL REFERENCES language(id),
    eligibility_epoch INTEGER NOT NULL
) STRICT;
CREATE TABLE journey_object (
    journey_id TEXT NOT NULL REFERENCES journey(id) ON DELETE CASCADE,
    object_id TEXT NOT NULL REFERENCES object(id),
    object_name TEXT NOT NULL,
    location TEXT NOT NULL,
    noticed INTEGER NOT NULL DEFAULT 0 CHECK(noticed IN (0,1)),
    started INTEGER NOT NULL DEFAULT 0 CHECK(started IN (0,1)),
    heard INTEGER NOT NULL DEFAULT 0 CHECK(heard IN (0,1)),
    PRIMARY KEY(journey_id,object_id)
) STRICT;
CREATE TABLE playback_fact (
    id TEXT PRIMARY KEY,
    object_id TEXT NOT NULL REFERENCES object(id) ON DELETE CASCADE,
    revision_id TEXT NOT NULL,
    language_id TEXT NOT NULL,
    started_ms INTEGER NOT NULL,
    ended_ms INTEGER,
    kind TEXT NOT NULL CHECK(kind IN ('whisper','prompt','general','conclusion')),
    waited INTEGER NOT NULL DEFAULT 0 CHECK(waited IN (0,1))
) STRICT;
CREATE TABLE playback_listener (
    playback_id TEXT NOT NULL REFERENCES playback_fact(id) ON DELETE CASCADE,
    journey_id TEXT NOT NULL REFERENCES journey(id) ON DELETE CASCADE,
    PRIMARY KEY(playback_id,journey_id)
) STRICT;
CREATE TABLE report_event (
    id TEXT PRIMARY KEY,
    story_id TEXT NOT NULL REFERENCES story(id) ON DELETE CASCADE,
    journey_id TEXT REFERENCES journey(id) ON DELETE CASCADE,
    object_id TEXT REFERENCES object(id),
    language_id TEXT,
    kind TEXT NOT NULL,
    occurred_ms INTEGER NOT NULL,
    received_ms INTEGER NOT NULL,
    timezone TEXT NOT NULL,
    offset_minutes INTEGER NOT NULL
) STRICT;
CREATE TABLE journey_step (
    event_id TEXT PRIMARY KEY REFERENCES report_event(id) ON DELETE CASCADE,
    journey_id TEXT NOT NULL REFERENCES journey(id) ON DELETE CASCADE,
    object_id TEXT NOT NULL REFERENCES object(id),
    playback_id TEXT REFERENCES playback_fact(id),
    occurred_ms INTEGER NOT NULL,
    UNIQUE(journey_id,playback_id)
) STRICT;
CREATE INDEX journey_steps_by_time ON journey_step(journey_id,occurred_ms,event_id);
CREATE TABLE placement_fact (
    id TEXT PRIMARY KEY,
    journey_id TEXT NOT NULL REFERENCES journey(id) ON DELETE CASCADE,
    node_id TEXT NOT NULL REFERENCES node(id),
    placed_ms INTEGER NOT NULL,
    removed_ms INTEGER,
    outcome TEXT CHECK(outcome IN ('prompt','conclusion','silent')),
    prompt_object_id TEXT REFERENCES object(id)
) STRICT;
CREATE TABLE placement_missing (
    placement_id TEXT NOT NULL REFERENCES placement_fact(id) ON DELETE CASCADE,
    object_id TEXT NOT NULL REFERENCES object(id),
    PRIMARY KEY(placement_id,object_id)
) STRICT;
CREATE TABLE daily_total (
    story_id TEXT NOT NULL REFERENCES story(id) ON DELETE CASCADE,
    day TEXT NOT NULL,
    language_id TEXT NOT NULL,
    started INTEGER NOT NULL DEFAULT 0 CHECK(started >= 0),
    finished INTEGER NOT NULL DEFAULT 0 CHECK(finished >= 0),
    did_not_finish INTEGER NOT NULL DEFAULT 0 CHECK(did_not_finish >= 0),
    PRIMARY KEY(story_id,day,language_id),
    CHECK(finished + did_not_finish <= started)
) STRICT;
CREATE TABLE issue_fact (
    id TEXT PRIMARY KEY,
    story_id TEXT REFERENCES story(id) ON DELETE CASCADE,
    object_id TEXT REFERENCES object(id),
    subject TEXT NOT NULL CHECK(subject IN ('hub','object','token','node')),
    kind TEXT NOT NULL,
    level TEXT NOT NULL CHECK(level IN ('fix_now','check_today','reminder')),
    raised_ms INTEGER NOT NULL,
    resolved_ms INTEGER
) STRICT;
CREATE INDEX issues_by_story_time ON issue_fact(story_id,raised_ms,resolved_ms);
CREATE TABLE active_issue (
    key TEXT PRIMARY KEY,
    fact_id TEXT NOT NULL UNIQUE REFERENCES issue_fact(id) ON DELETE CASCADE
) STRICT;
CREATE TABLE ingest_receipt (
    producer TEXT NOT NULL REFERENCES node(id),
    event_id TEXT NOT NULL,
    payload_digest TEXT NOT NULL,
    boot TEXT NOT NULL,
    expires_mono_ms INTEGER NOT NULL,
    PRIMARY KEY(producer,event_id)
) STRICT;
CREATE TABLE publish_outbox (
    id TEXT PRIMARY KEY,
    topic TEXT NOT NULL,
    payload TEXT NOT NULL,
    boot TEXT NOT NULL,
    expires_mono_ms INTEGER NOT NULL
) STRICT;
"""

OPERATING_INDICES = """
CREATE INDEX report_events_by_story_kind_time ON report_event(story_id,kind,occurred_ms,id);
CREATE INDEX journeys_by_conclusion ON journey(story_id,conclusion_ms)
    WHERE conclusion_ms IS NOT NULL;
"""

WHISPER_UPDATES = """
CREATE TABLE whisper_update (
    object_id TEXT NOT NULL REFERENCES object(id) ON DELETE CASCADE,
    saved_ms INTEGER NOT NULL,
    PRIMARY KEY(object_id,saved_ms)
) STRICT;
INSERT OR IGNORE INTO whisper_update
    SELECT o.id,a.occurred_ms FROM activity_log a
    JOIN object o ON o.id=json_extract(a.details,'$.object')
    WHERE a.kind='object_content_saved' AND json_extract(a.details,'$.purpose')='whisper'
      AND json_extract(a.details,'$.recording_changed')=1;
"""
