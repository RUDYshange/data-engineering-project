CREATE TABLE IF NOT EXISTS cdr_data.data_usage_raw (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_id TEXT NOT NULL,
    source_file TEXT,
    row_number INTEGER,
    msisdn TEXT NOT NULL,
    tower_id INTEGER NOT NULL,
    up_bytes BIGINT NOT NULL,
    down_bytes BIGINT NOT NULL,
    data_type TEXT NOT NULL,
    ip_address INET,
    website_url TEXT NOT NULL,
    event_datetime TIMESTAMP(6) NOT NULL,

    CONSTRAINT uq_cdr_data_event_id UNIQUE (event_id)
);

CREATE TABLE IF NOT EXISTS cdr_data.voice_calls_raw (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_id TEXT NOT NULL,
    source_file TEXT,
    row_number INTEGER,
    msisdn TEXT NOT NULL,
    tower_id INTEGER NOT NULL,
    call_type TEXT NOT NULL,
    dest_nr TEXT NOT NULL,
    call_duration_sec INTEGER NOT NULL,
    start_time TIMESTAMP(6) NOT NULL,

    CONSTRAINT uq_cdr_voice_event_id UNIQUE (event_id)
);

CREATE TABLE IF NOT EXISTS forex_data.forex_ticks_raw (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    timestamp TIMESTAMP(6) NOT NULL,
    pair_name VARCHAR(10) NOT NULL,
    bid_price NUMERIC(10,4) NOT NULL,
    ask_price NUMERIC(10,4) NOT NULL,
    spread NUMERIC(10,4) NOT NULL,

    CONSTRAINT uq_forex_tick_event UNIQUE (pair_name, timestamp)
);

CREATE TABLE IF NOT EXISTS crm_data.accounts_raw (
    raw_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    account_id INTEGER NOT NULL,
    owner_name VARCHAR(100),
    email VARCHAR(100),
    phone_number VARCHAR(100),
    modified_ts TIMESTAMP(6) NOT NULL,
    cdc_op VARCHAR(4) DEFAULT 'c',
    source_ts_ms BIGINT NOT NULL,

    CONSTRAINT uq_accounts_raw_event
        UNIQUE (account_id, source_ts_ms)
);

CREATE TABLE IF NOT EXISTS crm_data.addresses_raw (
    raw_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    account_id INTEGER NOT NULL,
    street_address VARCHAR(100),
    city VARCHAR(100),
    state VARCHAR(100),
    postal_code VARCHAR(100),
    country VARCHAR(100),
    modified_ts TIMESTAMP(6) NOT NULL,
    cdc_op VARCHAR(4) DEFAULT 'c',
    source_ts_ms BIGINT NOT NULL,

    CONSTRAINT uq_addresses_raw_event
        UNIQUE (account_id, source_ts_ms)
);

CREATE TABLE IF NOT EXISTS crm_data.devices_raw (
    raw_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    device_id INTEGER NOT NULL,
    account_id INTEGER,
    device_name VARCHAR(100),
    device_type VARCHAR(100),
    device_os VARCHAR(100),
    modified_ts TIMESTAMP(6) NOT NULL,
    cdc_op VARCHAR(4) DEFAULT 'c',
    source_ts_ms BIGINT NOT NULL,

    CONSTRAINT uq_devices_raw_event
        UNIQUE (device_id, source_ts_ms)
);
