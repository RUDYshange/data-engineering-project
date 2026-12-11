# Project Build Log (Days 1–15)

Chronological record of shipped components, architectural decisions, and verification checks across the team.

---

## Day 1 — Environment & Core Infrastructure Setup

### Member 2 — Streaming & High-Velocity Store (HVS)
- **Shipped:**
  - Configured the 3-node Redpanda cluster (`redpanda-0`, `redpanda-1`, `redpanda-2`), Redpanda Console (`:18084`), and ScyllaDB (`:9042`) in `docker-compose.yml`.
  - Added automated verification script (`scripts/verify_m2_setup.py`, 4/4 checks passing) and setup runbook (`docs/setup/hvs-streaming-setup.md`).
- **Key Decisions:**
  - Mitigated Risk 2 (container resource exhaustion) by capping ScyllaDB with `--smp 1 --memory 400M --overprovisioned 1 --developer-mode 1` and Docker resource limits (`1.0` CPU, `1g` RAM).
- **Verification:**
  - `rpk cluster health` returned `Healthy: true` across nodes `[0, 1, 2]`; `nodetool status` confirmed ScyllaDB `UN`; `cqlsh` verified DDL/DML queries.

### Member 3 — Storage & API Contracts
- **Shipped:**
  - Documented PostgreSQL (`wtc_analytics`) verification steps across `cdr_data`, `crm_data`, `forex_data`, and `prepared_layers` in `docs/setup/storage-api-setup.md`.
  - Drafted initial API and ingestion contracts in `docs/contracts/m3-contracts-decisions.md`.

### Member 1 & Member 4
- **Shipped:**
  - M1 verified `wal_level=logical` in `volumes/config/postgres/var/lib/postgresql/data/postgresql.conf` and SFTP configuration (`generate_sftp_config.py`).
  - M4 established repository structure, `.env.example`, `.gitignore`, and base `requirements.txt`.

---

## Day 2 — Contracts, Schemas & Mocks

### Member 2 — Streaming & High-Velocity Store (HVS)
- **Shipped:**
  - Locked ScyllaDB keyspace & table DDL (`hvs/schema/init_scylla.cql`: `wtc_hvs.subscriber_usage` storing both raw totals and WAK/ZAR totals on `PRIMARY KEY ((msisdn), start_time, category, usage_type)`) and idempotent seed + prepared-query script (`hvs/schema/seed_scylla.py --verify`).
  - Added idempotent Redpanda topic provisioning (`hvs/topics/create_topics.sh`) for `cdr-data-events` (3p, RF=3), `cdr-voice-events` (3p, RF=3), and `tick-data` (1p, RF=3).
  - Built deterministic mock CDR and Forex producers (`hvs/mocks/mock_cdr_producer.py`, `hvs/mocks/mock_forex_producer.py`) aligned to M1's `"data"` envelope and naive UTC microsecond ISO timestamps.
  - Locked M2 decisions (#3, #4, #5, #6, #7, #16, #17), Risk 1 60s SLA latency budget, and billing/FX formulas (`hvs/billing.py`, `hvs/requirements.txt`, `docs/contracts/m2-hvs-contracts.md`, `tests/test_billing_vectors.py`, `tests/test_hvs_mocks.py`), fixing the 1 GiB data vector to `49.0 ZAR` and locking FX mid-price conversion.

### Member 3 — API & Storage Contracts
- **Shipped:**
  - Implemented FastAPI endpoint validation and deduplicated Pydantic schemas (`api/main.py`, `api/schema.py`, `tests/test_api.py`, `tests/test_schema.py` — 27/27 tests passing).
  - Fixed `sql/create_raw_tables.sql` (removed duplicate `voice_calls_raw`, standardized CDR dedup on `UNIQUE (event_id)`) and wired automatic table creation into `pgsql/init_system.sh`.

### Member 1 & Member 4 — Ingestion, dbt & Team Contracts
- **Shipped:**
  - M1 implemented SFTP CSV parsing and `msisdn`-keyed publishing (`cdr/sftp_poller.py`, `tests/test_sftp.py` — 2/2 tests passing).
  - M4 shipped `shared/json_logging.py`, self-bootstrapping `run_tests.sh`, `dbt/wtc_analytics/` staging + `CDR-1`/`CDR-2` marts, and unified `docs/decisions.md` for team sign-off.

---

## Day 3–5 (Gate 1) — Stream Consumer Skeleton & ScyllaDB Query Readiness

### Member 2 — Streaming & High-Velocity Store (HVS)
- **Shipped (Day 3–4):**
  - Built Forex tick consumer (`hvs/consumer/tick_consumer.py`) maintaining latest `MRVZAR` and `WAKMRV` mid-prices in memory with JSON batch logging.
  - Built stream consumer skeleton (`hvs/consumer/stream_worker.py`) consuming `cdr-data-events`, `cdr-voice-events`, and `tick-data` under consumer group `d3-hvs-stream-worker` with separated `consume()`, `aggregate()`, and `flush()` steps ready for Day 6 windowing and Day 7–8 billing/ScyllaDB upserts.
  - Extended `tests/test_stream.py` to cover Day 2 CDR data/voice parsing, bucket aggregation, duplicate `event_id` skipping, malformed record handling, and structured JSON logs; verified `flake8` lint clean across all M2 modules and tests.
- **Verified (Day 5 — Gate 1):**
  - Confirmed `python -m hvs.schema.seed_scylla --verify` idempotently seeds sample rows for `2712345678` (including 00:00 and 01:00 UTC buckets for M3) and `27820000001` and returns matching rows via a `cassandra-driver` prepared-statement range query.
  - Confirmed live end-to-end smoke run of `StreamWorkerSkeleton` consuming mock CDR and Forex messages from Redpanda.

---

## M1 � Debezium PostgreSQL CDC (feature/D2-debezium)
### Progress recorded: 5 December 2026

### Shipped

- Added the existing Kafka Connect service configuration to the project
  Compose setup and created a filtered Debezium PostgreSQL image in
  `connect-image/Dockerfile` to reduce plugin discovery time.
- Implemented `scripts/register_debezium_connector.py`.
- Configured the PostgreSQL connector to use `pgoutput`, the existing
  `dbz_publication`, and the `crm_system` schema.
- Included `accounts`, `addresses` and `devices` in the connector
  table include list.
- Aligned the topic prefix with Decision 1:
  `wtc_prod_crm`.
- Added 11 mocked registration unit tests in
  `tests/test_debezium_registration.py`.
- Added an opt-in CDC integration test in
  `tests/test_debezium_integration.py`.
- Added `docs/debezium-setup.md` and illustrative CDC INSERT, UPDATE
  and DELETE fixtures under `docs/samples/cdc/`.
- Added Kafka Connect, Debezium and optional integration-test
  placeholders to `.env.example`.
- Extended `run_tests.sh` to lint the M1 registration and integration
  test files.

### PostgreSQL verification

- Confirmed `SHOW wal_level` returns `logical`.
- Created/updated the `debezium` login and replication role.
- Granted database CONNECT, schema USAGE and SELECT on all three
  CRM tables.
- Confirmed `dbz_publication` already exists.
- Verified publication membership for:
  `crm_system.accounts`,
  `crm_system.addresses`,
  `crm_system.devices`.
- Inspected the actual structures of all three CRM tables.

### Automated verification

- Debezium registration tests: 11 passed.
- Focused M1 test run: 18 passed, 1 skipped.
- Flake8 checks for the shared logging files and M1 Python files:
  completed without reported violations.
- CDC integration test: intentionally skipped unless
  `RUN_CDC_INTEGRATION=1` is enabled.
- Full project pytest run: 69 passed, 1 skipped, 2 errors.
  Both errors occurred in `tests/test_persistence.py` because
  `DB_HOST` was unavailable during persistence fixture setup.
  These errors are outside M1's assigned implementation.

### Current blockers

At the last infrastructure verification:

- `redpanda-0` was running but unhealthy.
- `redpanda-1` and `redpanda-2` had exited with code 139.
- Redpanda reported no elected controller and 28 leaderless partitions.
- Kafka Connect failed to obtain broker metadata
  (`TimeoutException: listNodes`).
- Kafka Connect REST API was not responding.

Consequently, live connector registration, CDC topic inspection,
and live INSERT event delivery remain unverified.

### Outstanding M1 work

- Restore healthy Redpanda broker infrastructure.
- Complete connector registration and verify connector/task status.
- Confirm the actual three CDC topic names in Redpanda Console.
- Test live INSERT events for accounts, addresses and devices.
- Capture Gate 1 CDC evidence.
- Communicate the agreed topic prefix and topic names to M3 and M4.
- Complete pull-request review and team sign-off.
- Complete remaining D1 reject-path and graceful-shutdown verification.

Synthetic CDC fixtures must not be treated as live Redpanda evidence.

