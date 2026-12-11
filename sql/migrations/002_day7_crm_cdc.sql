-- Add the Debezium source timestamp.
ALTER TABLE crm_data.accounts_raw
ADD COLUMN source_ts_ms BIGINT NOT NULL;

ALTER TABLE crm_data.addresses_raw
ADD COLUMN source_ts_ms BIGINT NOT NULL;

ALTER TABLE crm_data.devices_raw
ADD COLUMN source_ts_ms BIGINT NOT NULL;


-- Replace the old deduplication constraints.
ALTER TABLE crm_data.accounts_raw
DROP CONSTRAINT IF EXISTS uq_accounts_raw_event;

ALTER TABLE crm_data.accounts_raw
ADD CONSTRAINT uq_accounts_raw_event
UNIQUE (account_id, source_ts_ms);


ALTER TABLE crm_data.addresses_raw
DROP CONSTRAINT IF EXISTS uq_addresses_raw_event;

ALTER TABLE crm_data.addresses_raw
ADD CONSTRAINT uq_addresses_raw_event
UNIQUE (account_id, source_ts_ms);


ALTER TABLE crm_data.devices_raw
DROP CONSTRAINT IF EXISTS uq_devices_raw_event;

ALTER TABLE crm_data.devices_raw
ADD CONSTRAINT uq_devices_raw_event
UNIQUE (device_id, source_ts_ms);