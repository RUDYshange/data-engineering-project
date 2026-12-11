BEGIN;

-- Existing records are test data and can be discarded.
TRUNCATE TABLE
    cdr_data.data_usage_raw,
    cdr_data.voice_calls_raw
RESTART IDENTITY;


-- DATA USAGE TABLE

ALTER TABLE cdr_data.data_usage_raw
    DROP CONSTRAINT IF EXISTS uq_cdr_data_event;

ALTER TABLE cdr_data.data_usage_raw
    ADD COLUMN IF NOT EXISTS event_id TEXT;

ALTER TABLE cdr_data.data_usage_raw
    ADD COLUMN IF NOT EXISTS source_file TEXT;

ALTER TABLE cdr_data.data_usage_raw
    ADD COLUMN IF NOT EXISTS row_number INTEGER;

ALTER TABLE cdr_data.data_usage_raw
    ALTER COLUMN event_id SET NOT NULL;

ALTER TABLE cdr_data.data_usage_raw
    ADD CONSTRAINT uq_cdr_data_event_id
    UNIQUE (event_id);


-- VOICE CALLS TABLE

ALTER TABLE cdr_data.voice_calls_raw
    DROP CONSTRAINT IF EXISTS uq_cdr_voice_event;

ALTER TABLE cdr_data.voice_calls_raw
    ADD COLUMN IF NOT EXISTS event_id TEXT;

ALTER TABLE cdr_data.voice_calls_raw
    ADD COLUMN IF NOT EXISTS source_file TEXT;

ALTER TABLE cdr_data.voice_calls_raw
    ADD COLUMN IF NOT EXISTS row_number INTEGER;

ALTER TABLE cdr_data.voice_calls_raw
    ALTER COLUMN event_id SET NOT NULL;

ALTER TABLE cdr_data.voice_calls_raw
    ADD CONSTRAINT uq_cdr_voice_event_id
    UNIQUE (event_id);

COMMIT;