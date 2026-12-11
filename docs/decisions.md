# Project Architecture & Contract Decisions (Day 2 Lock)

**Status:** Draft. Written by M2 (merged to `main` in commit `eb1f430` and updated since) from the Day 2 contracts and the Day 3 blocker resolutions. **Nothing here is locked until its owner and all four members have ticked it.** Rows 1, 8, 12, 14 and 15 belong to M1 or M4 and were written for them by M2, so treat those as proposals for the owner to confirm or change. Only the M2 column is ticked today. All four members must tick sign-off before merging changes to topics, schemas, DDL, or API models.

**Reviewer's note (2 Dec):** the "Proposed contract" column is what the repository is aiming for. Where the code does not yet match, the row is marked *(not yet in code)*.

---

## 1. Three Blocking Decisions Resolved Before Day 3

1. **ScyllaDB & API Unit Alignment (`measure = 'WAK'` vs `bytes`/`seconds`):**
   - `wtc_hvs.subscriber_usage` stores both raw usage (`raw_total bigint`, `raw_measure text` in `{'bytes', 'seconds'}`) and priced usage (`zar_total double`, `wak_total double`, plus `total double` and `measure text` set to `'WAK'`) on the same primary key `((msisdn), start_time, category, usage_type)`.
   - `api/schema.py` accepts `total: int | float` (`>= 0`) and `measure: Literal["bytes", "seconds", "WAK"]`, returning `measure = "WAK"` by default per the D3 user story (with raw totals retained in ScyllaDB if the official spec requires raw units).
2. **Forex Conversion Price (`bid`, `ask`, or `mid`):**
   - Both D3 (real-time stream worker) and D7 (`CRM-1` dbt mart) convert `ZAR` to `WAK` using the **mid-price**: `mid_price = (bid_price + ask_price) / 2.0`, so `cost_wak = cost_zar / (mid_mrvzar * mid_wakmrv)`.
   - **Tick pair direction (Day 3 check):** `MRVZAR` quotes ZAR per 1 MRV and `WAKMRV` quotes MRV per 1 WAK (`1 WAK = WAKMRV * MRVZAR ZAR`), so `cost_wak = cost_zar / (mid_mrvzar * mid_wakmrv)` (division; would invert to multiplication only if pairs were quoted as `ZARMRV`/`MRVWAK`).
3. **Raw CDR Deduplication Key (`event_id`):**
   - `cdr_data.data_usage_raw` and `cdr_data.voice_calls_raw` enforce `UNIQUE (event_id)` where `event_id = "<source_file>:<row_number>"` (already stamped by `cdr/sftp_poller.py`). `ON CONFLICT (event_id) DO NOTHING` guarantees replay idempotency without dropping distinct events that share a timestamp and tower.

---

## 2. All 17 Plan Decisions & Spec Checks

| # | Decision | Owner | Proposed contract | M1 | M2 | M3 | M4 |
| :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **1** | Topic names & CDC prefix | M1 | CDR/tick topics: `cdr-data-events`, `cdr-voice-events`, `tick-data`; CDR JSON envelope wraps row fields under `"data": {...}` with top-level `event_id`, `source_file`, `row_number` (`cdr/sftp_poller.py` & `hvs/mocks/mock_cdr_producer.py`). Debezium `topic.prefix = wtc_prod_crm` producing `wtc_prod_crm.crm_system.{accounts,addresses,devices}`. *(CDC part not yet in code: no connector is registered and there is no Kafka Connect service)* | [ ] | [x] | [ ] | [ ] |
| **2** | API timestamp format | M3 | 14-digit `YYYYMMDDHHMMSS` for query `start_time` and `end_time`; `YYYY-MM-DD HH:MM:SS` for inner `usage[].start_time`. | [ ] | [x] | [x] | [ ] |
| **3** | Meaning of 60 s SLA | M2 | Measured from CDR record append timestamp in Redpanda to updated totals readable in ScyllaDB (`wtc_hvs.subscriber_usage`); `sla_elapsed_ms` logged on every flush. | [ ] | [x] | [ ] | [ ] |
| **4** | ScyllaDB `start_time` bucket | M2 | 1-hour UTC buckets (`YYYY-MM-DD HH:00:00+0000`) aligned with `cdr_summary_rollups` 60-minute window. | [ ] | [x] | [ ] | [ ] |
| **5** | Replay safety & duplicates | M1, M2 | D1 stamps `event_id = "<file>:<row>"`; D3 tracks counted `event_id`s per active window, upserts absolute totals to ScyllaDB, and commits Redpanda offsets only after ScyllaDB write succeeds. *(D3 half not yet in code: the worker skeleton de-duplicates `event_id` inside a batch only, and nothing is written to ScyllaDB yet)* | [ ] | [x] | [ ] | [ ] |
| **6** | Late & out-of-order events | M2 | Event-time windows (`event_datetime` / `start_time`), periodic flush every 10–15 s, immediate re-flush of affected `(msisdn, start_time)` bucket on late arrival. | [ ] | [x] | [ ] | [ ] |
| **7** | Forex edge cases | M2 | Keep latest `MRVZAR` and `WAKMRV` mid-prices in memory; hold CDR events (do not commit offsets) until both pairs have a tick; emit structured warning if latest tick exceeds `FX_STALE_THRESHOLD_SEC` (300 s). | [ ] | [x] | [ ] | [ ] |
| **8** | Timezone | M1 | Store and compare all timestamps in **UTC** (`postgresql.conf` is `Etc/UTC`; SFTP generator timestamps are treated as naive UTC). *M1 has not confirmed the zone of the SFTP CSVs.* | [ ] | [x] | [ ] | [ ] |
| **9** | Where D6 gets CDR rows | M3 | D6 consumes `cdr-data-events` and `cdr-voice-events` from Redpanda so each SFTP CSV is read once. | [ ] | [x] | [x] | [ ] |
| **10** | Raw table dedup keys | M3 | CDR tables: `UNIQUE (event_id)`. Forex ticks: `UNIQUE (pair_name, timestamp)`. CRM raw tables: `UNIQUE (account_id, modified_ts)` / `UNIQUE (device_id, modified_ts)` (or source LSN/ts). | [ ] | [x] | [x] | [ ] |
| **11** | Tower session rule | M4 | `>= 3` consecutive data events on the same `tower_id` per `msisdn`, ordered by `(event_datetime, id)` with no max time-gap split (`cdr_tower_sessions.sql`). | [ ] | [x] | [ ] | [x] |
| **12** | EMA and ATR details | M4 | Seed EMA-8 and EMA-21 with the first bar's `open` price (`k = 2 / (N + 1)`). Compute True Range on M1/M30/H1 OHLC bars (`max(H-L, |H-prev_C|, |L-prev_C|)`) and smooth over `N` periods (`8` and `21`) via Wilder/EMA smoothing; document in `forex_technicals_ohlc.md`. *(proposal by M2; M4 owns this and has not confirmed; the model does not exist yet)* | [ ] | [x] | [ ] | [ ] |
| **13** | API status rules | M3 | `200` with matching rows; `400` on missing/invalid params or `start_time > end_time`; `401` on failed Basic Auth; `404` on valid request with 0 rows; `503` if ScyllaDB is unreachable. *(404 and 503 not yet in code: the API still returns static data)* | [ ] | [x] | [x] | [ ] |
| **14** | CDC event handling | M1, M4 | D6 persists Debezium `op` (`c/u/d/r`), `source_ts_ms`, and `after` (or `before` on delete) row image into `crm_data.*_raw`; logs and skips `null`-payload tombstones. dbt derives latest state per entity and filters out `op = 'd'`. *(partly in code: the raw CRM tables have `cdc_op`, but no source timestamp, no tombstone handling and no CDC consumer exist)* | [ ] | [x] | [ ] | [ ] |
| **15** | Debezium & DB access | M1 | Debezium `PostgresConnector` (`pgoutput`) runs in Kafka Connect against `wtc_prod` (`wal_level=logical` already set in `postgresql.conf`); connector registered via idempotent script against Connect REST API. *(not yet in code)* | [ ] | [x] | [ ] | [ ] |
| **16** | Redpanda layout | M2 | Replication factor `3` across `redpanda-0..2`; `3` partitions on `cdr-data-events` and `cdr-voice-events` keyed by `msisdn`; `1` partition on `tick-data`; separate consumer groups per service. | [ ] | [x] | [ ] | [ ] |
| **17** | Data unit | M2 | `1 GiB = 1024^3 = 1,073,741,824 bytes`. | [ ] | [x] | [ ] | [ ] |
| **+** | Official WTC spec check | All | **Not yet done.** All names, formulas and endpoints still need to be checked against the official curriculum brief; any discrepancy updates this table before code changes. (The M2 tick was removed because no record of the check exists. M2: re-tick it once you have checked.) | [ ] | [ ] | [ ] | [ ] |
| **+** | Fix 1 GiB data vector | M2 | `1,073,741,824 bytes * 49 / 1024^3 = 49.0 ZAR` (corrects the `4 ZAR` typo in the plan table; verified in `tests/test_billing_vectors.py`). | [ ] | [x] | [ ] | [ ] |

---

## 3. Review notes (found when checking the repository against this file)

1. **`measure` in the API response: check against the curriculum before the API reads ScyllaDB.** The decision above makes the API return `measure = "WAK"`. The curriculum's example response returns `bytes` and `seconds` (for example `"total": 12312323, "measure": "bytes"`). Because the table holds both raw and WAK values, either choice is cheap. Ask a tutor which the assessors expect. If the answer is "match the example", the API should return `raw_total` and `raw_measure`, and WAK stays internal. Do not leave this to Day 14.
2. **Tick pair direction is M2's reading, not a spec check.** The note under decision 7 says `1 WAK = WAKMRV * MRVZAR ZAR`, so conversion divides. That follows from how M2 interprets the pair names; confirm it against the curriculum text or a tutor, because a reversed reading inverts every WAK figure.
3. **`docs/contracts/m3-contracts-decisions.md` still describes the old design:** the composite dedup key for CDR data, `measure` limited to bytes and seconds, and status "Proposed". Update it to match `sql/create_raw_tables.sql` and `api/schema.py`, or the repository will contain two contradictory contracts.
4. **Files owned by M3 were changed by M2** (`api/schema.py`, `sql/create_raw_tables.sql`, `pgsql/init_system.sh`, `docker-compose.yml`). The fixes are sensible, but the Git rules say shared contract files need an announcement and a review by their owner. M3 should read that diff.
5. **Decision 14 is only half supported.** The table has `cdc_op` but no source timestamp column and no place for the `before` image; decide whether `modified_ts` is enough.
6. **Initialisation scripts run only on first start.** `pgsql/init_system.sh` creates the raw tables only when the Postgres data directory is empty. Teammates with an existing `volumes/data/postgres` must run `sql/create_raw_tables.sql` by hand or recreate that directory.
