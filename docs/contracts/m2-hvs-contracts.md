# Member 2 Contracts — Streaming & High-Velocity Store (HVS)

**Status:** Locked on Day 2 (`M2-Day2-Contracts`) — Ready for team sign-off.

---

## 1. Locked Decisions Owned by M2

| Decision # | Topic | Locked Contract |
| :--- | :--- | :--- |
| **#3** | **60s SLA Definition** | Measured from the moment a CDR message lands in Redpanda (`record.timestamp` / broker append time) until updated subscriber totals are readable via CQL in `wtc_hvs.subscriber_usage`. D3 logs `sla_elapsed_ms` on every ScyllaDB flush. |
| **#4** | **ScyllaDB `start_time` Bucket** | Truncated event timestamp in **UTC** (`YYYY-MM-DD HH:00:00+0000`) using **1-hour buckets**, matching M4's hourly window rollup (`cdr_summary_rollups`) and hourly WAK balance grain. |
| **#5** | **Replay Safety & Deduplication** *(with M1)* | Every CDR event carries a deterministic `event_id = "<source_file>:<row_number>"`. D3 tracks counted `event_id`s per active window, skips duplicates, **upserts absolute window totals** into ScyllaDB, and commits Kafka consumer offsets **only after** the ScyllaDB write succeeds. |
| **#6** | **Late & Out-of-Order Events** | Aggregations run in **event-time windows** (`event_datetime` for data, `start_time` for voice). D3 flushes dirty windows every **10–15 seconds** and triggers an immediate **re-flush** of the affected `(msisdn, start_time)` bucket when a late event arrives within the watermark window. |
| **#7** | **Forex Edge Cases** | D3 keeps the latest tick per pair (`MRVZAR`, `WAKMRV`) in memory. If no tick has arrived yet for a required pair, D3 **holds** CDR events (without committing offsets for held partitions) until a valid tick arrives. If the latest tick age exceeds `FX_STALE_THRESHOLD_SEC` (default: `300s`), D3 logs a structured `WARNING` alert and continues using the last known rate. |
| **#16** | **Redpanda Topic Layout** | Replication factor **3** across `redpanda-0..2`. CDR topics (`cdr-data-events`, `cdr-voice-events`) use **3 partitions** keyed by `msisdn`. `tick-data` uses **1 partition** to preserve strict tick ordering. Each downstream consumer uses a distinct `group.id` (`d3-hvs-stream-worker`, `m3-cdr-persistence`). |
| **#17** | **Data Unit** | Binary gibibytes: `1 GiB = 1024^3 = 1,073,741,824 bytes`. |

---

## 2. Billing Formulas & Verified Test Vectors

* **Data Cost (ZAR):** `total_bytes * 49 / (1024 ** 3)` (`49 ZAR` per GiB, billed by the byte; `total_bytes = up_bytes + down_bytes`)
* **Voice Cost (ZAR):** `call_duration_sec * (1 / 60)` (`1 ZAR` per minute, billed by the second)
* **WAK Conversion:** `cost_zar / (MRVZAR * WAKMRV)` (`1 WAK = WAKMRV MRV` and `1 MRV = MRVZAR ZAR`)

| Vector | Input | Expected Output | Notes |
| :--- | :--- | ---: | :--- |
| **Data (1 GiB)** | `1,073,741,824` bytes | `49.0 ZAR` | Fixes the `4 ZAR` typo in the execution plan table |
| **Voice (1 min)** | `60` seconds | `1.0 ZAR` | Billed per second (`60 * 1/60`) |
| **FX Conversion** | `12.0 ZAR`, `MRVZAR=2.0`, `WAKMRV=3.0` | `2.0 WAK` | `12.0 / (2.0 * 3.0) = 2.0 WAK` |
| **End-to-End Data** | `1,073,741,824` bytes, `MRVZAR=2.0`, `WAKMRV=3.5` | `7.0 WAK` | `49.0 / (2.0 * 3.5) = 7.0 WAK` |

---

## 3. Risk 1: 60-Second End-to-End SLA Budget

| Pipeline Stage | Target Budget | Worst-Case Ceiling | Configuration / Mechanism |
| :--- | ---: | ---: | :--- |
| **1. Producer batching (`linger.ms`)** | 20 ms | 100 ms | `linger_ms=20`, `acks=all` |
| **2. Consumer poll interval** | 250 ms | 1,000 ms | `consumer_timeout_ms=500`, `max_poll_records=500` |
| **3. In-memory event-time window flush** | 10,000 ms | 15,000 ms | Periodic flush every **10 s** (max **15 s**) |
| **4. ScyllaDB upsert + offset commit** | 50 ms | 500 ms | Prepared CQL statements, `LOCAL_ONE` consistency |
| **Total Pipeline Latency** | **~10.3 s** | **~16.6 s** | **43.4 s safety margin** under the 60.0 s SLA |

---

## 4. ScyllaDB & Redpanda Schema Alignment (M2 ↔ M3)

* **DDL File:** `hvs/schema/init_scylla.cql` (`wtc_hvs.subscriber_usage`)
* **Primary Key:** `((msisdn), start_time, category, usage_type)`
* **Category & Usage Type Values:**
  * `category = 'data'` $\rightarrow$ `usage_type` in `('video', 'audio', 'image', 'text', 'application')`
  * `category = 'call'` $\rightarrow$ `usage_type` in `('voice', 'video')`
* **Measure Alignment Note for M3:** Per the API user story (*"usage totals priced in WAK within 60 seconds of an event"*), D3 writes priced totals with `measure = 'WAK'`. Confirm with M3 in the Day 2 decisions session that `usage[].measure` returns `'WAK'` (no ScyllaDB DDL change required either way).
* **CDR Event Envelope Alignment (M1 ↔ M2 ↔ M3):** `hvs/mocks/mock_cdr_producer.py` emits the exact envelope produced by `cdr/sftp_poller.py`: top-level `event_id`, `source_file`, `row_number`, and nested `data` dict with naive UTC microsecond ISO-8601 timestamps (`YYYY-MM-DDTHH:MM:SS.ffffff`).
* **Stream Worker Skeleton (Day 3–4):** `hvs/consumer/tick_consumer.py` (`LatestTickState`, `d3-tick-consumer`) maintains latest `MRVZAR`/`WAKMRV` mid-prices; `hvs/consumer/stream_worker.py` (`StreamWorkerSkeleton`, `d3-hvs-stream-worker`) consumes `cdr-data-events`, `cdr-voice-events`, and `tick-data` with decoupled `consume()`, `aggregate()`, and `flush()` stages ready for Day 6 windowing, Day 7 ZAR/WAK billing, and Day 8 ScyllaDB upserts.
* **Python Dependencies & Seeding:** Install `hvs/requirements.txt` (includes `pyasyncore` for `cassandra-driver` on Python 3.12+). Run `python -m hvs.schema.seed_scylla --verify` to idempotently ensure the `wtc_hvs` schema, seed deterministic Gate 1 rows, and execute a prepared-statement range query check.
