# Member 2 Work Explained: Streaming and the High-Velocity Store

Owner: M2. Last updated Sat 5 Dec 2026, on branch `feature/D3-worker-container`, after `main` at `939c64b`.
Purpose: explain what M2 built, why, which files hold it, and how it affects the rest of the project. Update this file at the end of each plan day.

**Status labels.** *Recorded* means M2's notes say it was run. *Reviewed* means the code was read. Neither means the review re-ran it. Re-run the commands in section 6 before showing anything at a gate.

---

## 1. What M2 owns, in one paragraph

M2 owns the fast path: CDR events arrive in Redpanda, a stream worker prices them in ZAR and WAK, and the totals are written to ScyllaDB where M3's API reads them within 60 seconds. M2 also owns the topic layout, the pricing maths and the contract decisions that M1, M3 and M4 code against.

```
SFTP CSV -> poller (M1) -> Redpanda topics -> stream worker (M2) -> ScyllaDB -> API (M3)
                              ^                     ^
                         tick-data (forex)    latest MRVZAR / WAKMRV mid-prices
```

---

## 2. Work completed, by plan day

### Day 1: Infrastructure
- **What:** three Redpanda brokers (`redpanda-0..2`), Redpanda Console, and a ScyllaDB node capped to `--smp 1 --memory 400M --overprovisioned 1 --developer-mode 1`.
- **Why:** the streaming path needs a replicated broker set (RF 3 survives losing a broker) and a wide-column store with fast single-partition reads. The cap keeps ScyllaDB from taking the whole laptop.
- **Files:** `docker-compose.yml` (the `scylladb` service, port 9042, `scylladb` volume, `cqlsh` healthcheck), `scripts/verify_m2_setup.py` (four checks: Redpanda, Console, ScyllaDB, ScyllaDB resources).
- **Impact:** every other member's stream or API work starts from these services. Caveat: the verify script runs commands through `wsl`, so it fails on Linux and macOS.

### Day 2: Contracts and schema
- **What:** the ScyllaDB table, the topic layout, the billing formulas with test vectors, and the 60-second SLA budget.
- **Why:** M1, M3 and M4 need fixed shapes before writing code. Changing a key later means re-keying data.
- **Files:**
  - `hvs/schema/init_scylla.cql`: keyspace `wtc_hvs`, table `subscriber_usage`, primary key `((msisdn), start_time, category, usage_type)`, clustering `start_time DESC`. Columns: `total`, `measure`, `raw_total`, `raw_measure`, `zar_total`, `wak_total`, `updated_at`.
  - `hvs/topics/create_topics.sh`: idempotent topic creation. `cdr-data-events` and `cdr-voice-events` have 3 partitions, `tick-data` has 1, all RF 3.
  - `docs/contracts/m2-hvs-contracts.md`: decisions 3, 4, 5, 6, 7, 16, 17, the billing vectors, the SLA budget.
  - `docs/decisions.md`: the unified 17-decision table (status Draft until all four members tick).
- **Why these choices:**
  - `msisdn` as partition key: the API asks "usage for this subscriber in this window", so one partition answers it.
  - Hourly UTC `start_time` buckets: matches M4's hourly rollups, so the two stores can be compared.
  - Topics keyed by `msisdn`: all events for one subscriber land on one partition, so they are processed in order by one consumer.
  - `tick-data` on one partition: forex ticks must stay in strict order.
  - Raw and priced columns side by side: the API can return WAK or raw bytes/seconds without a schema change (see open question 1).
- **Impact:** M3's API models, M1's envelope and M4's hourly grain all depend on this. It is the main shared contract.

### Day 3: Pricing maths and forex ticks
- **What:** the pure billing functions and the latest-tick state.
- **Why:** pricing is the part assessors check numerically, so it is separated from I/O and tested against fixed vectors.
- **Files:**
  - `hvs/billing.py`: `calculate_data_cost_zar` (bytes x 49 / 1024^3), `calculate_voice_cost_zar` (seconds / 60), `calculate_mid_price` ((bid+ask)/2), `convert_zar_to_wak` (ZAR / (MRVZAR x WAKMRV)).
  - `hvs/consumer/tick_consumer.py`: `LatestTickState` holds the latest mid-price for `MRVZAR` and `WAKMRV`; `is_ready()` is true only when both exist; `ForexTickConsumer` reads `tick-data` in group `d3-tick-consumer`.
  - `tests/test_billing_vectors.py`: 1 GiB = 49 ZAR, 90 s = 1.5 ZAR, 12 ZAR at 2 and 3 = 2 WAK, 1 GiB at 2 and 3.5 = 7 WAK, plus the mid-price test.
- **Impact:** M4's CRM-1 model must use the same mid-price and direction, or the stream and the dbt balance will disagree. The `4 ZAR` typo in the plan table was corrected to 49.

### Day 4 to 5: Mocks and stream worker skeleton (Gate 1)
- **What:** deterministic CDR and forex producers that use M1's envelope, and a worker skeleton with separate consume, aggregate and flush steps.
- **Why:** M2 could not wait for the real poller. The mocks let the worker be built and tested now, and the envelope match means the real poller swaps in later.
- **Files:**
  - `hvs/mocks/mock_cdr_producer.py`: golden subscriber `27820000001` includes the exact 1 GiB vector; envelope `{event_id: "<file>:<row>", source_file, row_number, data:{...}}`; naive UTC microsecond timestamps.
  - `hvs/mocks/mock_forex_producer.py`: deterministic ticks.
  - `hvs/consumer/stream_worker.py`: `StreamWorkerSkeleton` with consume, aggregate (hourly `WindowBucket`, duplicate `event_id` skipped within a batch), flush, SIGTERM/SIGINT stop, offsets committed after processing, group `d3-hvs-stream-worker`.
  - `hvs/schema/seed_scylla.py`: creates the schema and writes sample rows; `python -m hvs.schema.seed_scylla --verify` runs the range query the API will use.
  - `hvs/requirements.txt`: `kafka-python`, `cassandra-driver`, `pyasyncore` (Python 3.12+), `python-json-logger`.
  - `tests/test_stream.py`, `tests/test_hvs_mocks.py`: cover consume, duplicate skip, a malformed record being skipped, and JSON log messages.
- **Impact:** gives M1 and M3 a producer to test against. Gate 1 evidence still needed: the `--verify` output and a Console screenshot.

---

## 3. Days 6 to 9: the worker becomes real

| What was added | Where | Why |
|---|---|---|
| Running totals per (msisdn, start_time, category, usage_type) | `hvs/consumer/stream_worker.py` | A second batch for the same hour adds to the total instead of overwriting it |
| Only changed ("dirty") buckets are flushed, as absolute totals | same | A restart or replay writes the same value again, so nothing is double counted (decision 5) |
| Timed flush every 10 s, and an immediate flush when a late event lands in an already written bucket | same | Decision 6: late events re-flush their window |
| Pricing wired in: ZAR from bytes or seconds, then WAK from the latest MRVZAR and WAKMRV mid-prices | `hvs/billing.py` used by the worker | Decision 17 and the plan vectors |
| Events are held until both ticks exist | same | Decision 7: never write a wrong WAK cost |
| Bad forex ticks are skipped inside the batch | `hvs/consumer/tick_consumer.py` | One bad tick must not stop the worker |
| `sla_elapsed_ms` logged on every flush, warning above 60 s | worker | Decision 3: the SLA is measured, not claimed |
| ScyllaDB upsert through a sink, offsets committed only after a good write | `hvs/storage/scylla_sink.py` | Decision 5. If the write fails the buckets stay dirty and are retried |
| Rebuild from the earliest offsets on start (`REBUILD_FROM_EARLIEST`) | worker | Totals live in memory, so a restart re-reads the topics. Dedup by `event_id` keeps it safe |
| Load generator and SLA summary | `hvs/benchmark/load_cdr.py`, `scripts/summarize_sla.py` | Day 9 benchmark |
| Worker container | `hvs/Dockerfile`, compose service `stream-worker` | Part of `docker compose up` |

### Day 10 evidence (Sat 5 Dec 2026)

- **Restart test:** ScyllaDB totals before and after restarting the worker were identical (18 rows). No double counting, no lost rows.
- **Benchmark** (`docs/benchmark.md`): 3,000 events at each rate, all under the 60 s limit. Medians 30, 63 and 98 ms at 50, 100 and 200 events/s. Worst case 8.9 s.
- **Billing vectors** appear correctly in ScyllaDB: 1 GiB = 49 ZAR, 60 s of voice = 1 ZAR, 90 s = 1.5 ZAR.

### Days 13 and 14: observability and health

- `hvs/metrics.py`: Prometheus metrics on port 8000 in the container (18090 on the host): flush latency histogram, rows written, flushes, write failures, late events, SLA breaches, held buckets, last flush time.
- `hvs/health.py`: the poll loop touches a heartbeat file twice a second. The container healthcheck runs `python -m hvs.health` and fails if the file is older than 30 s.
- `topics-init` compose service creates the three topics before the worker starts, so a clean start needs no manual step.
- `tests/test_worker_observability.py` covers all of it.

### Known limits

- Buckets and `event_id` sets are never evicted, so memory grows over a long run.
- Most events in the benchmark took the late-event path (immediate flush), so the worker writes about one row per event. That buys low latency at the cost of more ScyllaDB writes.
- After a restart the first flush logs a huge `sla_elapsed_ms` for old events. That is backlog, not a breach.
- ScyllaDB runs in developer mode with one core, so these numbers are laptop numbers.

---

## 4. How M2's work affects the other members

| Member | Depends on M2 for | Risk if M2 slips |
|---|---|---|
| M1 | Topic names and envelope. M2's mocks copy M1's envelope, so any change to the poller envelope breaks M2's parser. | Poller output and worker input drift apart |
| M3 | The ScyllaDB table and the `measure` rule. The API replaces `STATIC_USAGE` with a query on `wtc_hvs.subscriber_usage`. | API has nothing real to read on Gate 2 |
| M4 | Mid-price and tick direction for the CRM-1 hourly WAK balance. | Stream and dbt balances disagree |

---

## 5. Open questions only a tutor or teammate can settle

1. **API `measure`.** The decision returns `WAK`; the curriculum example shows `bytes` and `seconds`. Ask a tutor. The table holds both, so the fix is one line in the API.
2. **Tick direction.** `1 WAK = WAKMRV x MRVZAR ZAR` is M2's reading of the pair names, so conversion divides. If the pairs are quoted the other way, every WAK figure is inverted.
3. **Spec check.** No record exists of checking names and formulas against the official brief. Do it and tick the row.
4. **Owner sign-off.** Decisions 1, 8, 12, 14 and 15 were drafted by M2 for M1 and M4 and need their confirmation.

---

## 6. Re-run before any gate

```bash
docker compose up -d redpanda-0 redpanda-1 redpanda-2 scylladb
bash hvs/topics/create_topics.sh
python -m hvs.schema.seed_scylla --verify
python -m pytest tests/test_billing_vectors.py tests/test_stream.py tests/test_hvs_mocks.py tests/test_scylla_sink.py tests/test_worker_observability.py -q
```

Paste the output into the Gate 1 issue.

---

## 7. What is left (Days 11 to 15)

- Day 11: audit billing against the section 07 vectors (tests already cover them; record the result).
- Day 14: clean start from `docker compose down -v` with no manual steps; confirm the SIGTERM flush on a live window.
- Day 15: demo the real-time segment and the resilience cases (kill the worker, stop one Redpanda broker, pause ScyllaDB).
- Open questions in section 5 still need a tutor or teammate.

## 8. Log

| Date | Change | Files |
|---|---|---|
| 3 Dec | Initial explainer written from reviewed code | this file |
| 5 Dec | Days 6 to 9 worker, restart test, benchmark, container, metrics, healthcheck, topic init | worker, sink, load generator, Dockerfile, compose, `docs/benchmark.md` |
