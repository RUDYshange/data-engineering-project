#!/usr/bin/env python3
"""Create GitHub milestones, labels and issues for the WTC capstone, keeping the
Merged Execution Plan exactly as written: all 15 plan days, every member's cell,
every section 05 checklist, the 17 decisions, gates, standards, resilience matrix,
risks and the demo plan.

Dry run by default: nothing is created until you pass --apply.

Needs the GitHub CLI (gh), logged in:      gh auth login
For the Project board step, also run once: gh auth refresh -s project

Calendar (weekdays only, starting Mon 23 Nov 2026):
  --calendar compressed  (default) Days 1-5 on 23-27 Nov, then two plan days per
                         calendar day: Days 6-14 on 30 Nov - 4 Dec, Day 15 (demo)
                         on Mon 7 Dec. Fits the 10 working days before demo week.
  --calendar plan        the plan's own pace: one plan day per weekday,
                         Day 15 = Fri 11 Dec.

Examples
  python3 create_issues_full_plan.py --repo YOU/REPO                      # dry run
  python3 create_issues_full_plan.py --repo YOU/REPO --apply --limit 2    # try 2
  python3 create_issues_full_plan.py --repo YOU/REPO --apply \
      --assign M1=alice,M2=bob,M3=carol,M4=dave \
      --project-owner YOU --project-number 1
Safe to re-run: issues, labels and milestones that already exist are skipped.
"""
import argparse
import subprocess
import sys
import time
from datetime import date, timedelta

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MEMBERS = ["M1", "M2", "M3", "M4"]


def label(d):
    return f"{WEEKDAYS[d.weekday()]} {d.day} {MONTHS[d.month - 1]}"


def calendar(kind):
    if kind == "plan":
        out, d = {}, date(2026, 11, 23)
        for n in range(1, 16):
            while d.weekday() >= 5:
                d += timedelta(days=1)
            out[n] = d
            d += timedelta(days=1)
        return out
    pairs = {1: (11, 23), 2: (11, 24), 3: (11, 25), 4: (11, 26), 5: (11, 27),
             6: (11, 30), 7: (11, 30), 8: (12, 1), 9: (12, 1), 10: (12, 2),
             11: (12, 2), 12: (12, 3), 13: (12, 3), 14: (12, 4), 15: (12, 7)}
    return {n: date(2026, m, d) for n, (m, d) in pairs.items()}


def day_ms(n):
    return "G1" if n <= 5 else "G2" if n <= 10 else "G3" if n <= 14 else "DEMO"


def milestones(cal):
    return {
        "G1": (f"Gate 1 - Day 5 ({label(cal[5])})", cal[5],
               "Mocks become real events. Real SFTP and CDC events in Redpanda Console, "
               "Day 2 contract unchanged or every change agreed, JSON logging and one passing test per member."),
        "G2": (f"Gate 2 - Day 10 ({label(cal[10])})", cal[10],
               "End to end inside the SLA. One SFTP file reaches an API response on a clean "
               "environment, inside the SLA; raw tables and dbt models hold the same data."),
        "G3": (f"Gate 3 - Day 14 ({label(cal[14])})", cal[14],
               "Clean-environment run. A full run from docker compose down -v succeeds with "
               "no manual steps and run_tests.sh passes. Day 14 doubles as buffer."),
        "DEMO": (f"Demo - Day 15 ({label(cal[15])})", cal[15],
                 "Final demo and code walkthrough, 15 to 20 minutes."),
    }


LABELS = {
    "M1": ("2563eb", "Member 1: Ingestion and CDC"),
    "M2": ("7c3aed", "Member 2: Streaming and HVS"),
    "M3": ("059669", "Member 3: API and storage"),
    "M4": ("b45309", "Member 4: Analytics and DevOps"),
    "team": ("6b7280", "Whole team"),
    "D1": ("0e7490", "SFTP to Redpanda"),
    "D2": ("0e7490", "CRM change data capture"),
    "D3": ("0e7490", "Stream worker"),
    "D4": ("0e7490", "ScyllaDB high-velocity store"),
    "D5": ("0e7490", "Usage REST API"),
    "D6": ("0e7490", "Raw persistence"),
    "D7": ("0e7490", "Prepared layers with dbt"),
    "epic": ("8b5cf6", "Deliverable checklist (section 05)"),
    "infra": ("64748b", "Infrastructure, setup, contracts, standards, docs"),
    "gate": ("dc2626", "Gate check"),
    "demo": ("f59e0b", "Demo preparation"),
}

DOD = {
    "code": """### Definition of Done
**No tests, no merge.** This issue is not closed until every box is ticked.
- [ ] Unit tests written for this change (pytest, under `tests/`) and passing via `./run_tests.sh`
- [ ] Logs are JSON through the shared logging utility (no `print`)
- [ ] Long-running service: SIGTERM/SIGINT handled and a container healthcheck exists
- [ ] No secrets in code: credentials come from env vars / `.env` (kept out of Git)
- [ ] Lint clean (flake8 or ruff)
- [ ] Pull request from a feature branch, reviewed by another member
- [ ] Any change to a topic, schema, table or API response announced to all four members before merging""",
    "dbt": """### Definition of Done
**No tests, no merge.** This issue is not closed until every box is ticked.
- [ ] dbt tests (`unique`, `not_null`, `relationships`) written and passing for every model touched
- [ ] `dbt run` and `dbt test` pass with zero errors
- [ ] Modelling choices (session rule, EMA/ATR reading, etc.) written into the model docs
- [ ] No secrets in code (env vars / profiles only); pull request reviewed by another member
- [ ] Any scripts or runner steps added have pytest tests passing via `./run_tests.sh`""",
    "infra": """### Definition of Done
- [ ] Documented (README or `docs/`) so a teammate can repeat it from a clean checkout
- [ ] No secrets in code: credentials come from env vars / `.env` (kept out of Git)
- [ ] Pull request from a feature branch, reviewed by another member
- [ ] Any change to a shared contract announced to all four members before merging
- [ ] Anything here that runs code has tests in `tests/` and passes `./run_tests.sh`""",
    "epic": """### Definition of Done
- [ ] Every checklist item above is ticked
- [ ] All day-task issues carrying this deliverable's label are closed
- [ ] Its pytest file passes in `./run_tests.sh` and it writes JSON log lines (dbt: `dbt test` passes)
- [ ] No secrets in code; pull request reviewed by another member""",
    "team": """### Definition of Done
- [ ] Written into `docs/` and committed to Git
- [ ] All four members have acknowledged on this issue""",
    "gate": """### Definition of Done
- [ ] Shown working (log output or screenshot attached to this issue), not just claimed
- [ ] Every failure found becomes a new issue with an owner""",
    "demo": """### Definition of Done
- [ ] Rehearsed from a clean environment
- [ ] Demo commands saved as scripts, no live typing
- [ ] Anything that runs code has tests and passes `./run_tests.sh`""",
}

# ------------------------------------------------------------ reference text
FORMULAS = """```
Voice cost (ZAR) = call seconds x 1/60
Data cost  (ZAR) = total bytes x 49 / 1024^3
Cost (WAK)       = Cost (ZAR) / (MRVZAR x WAKMRV)
```
Test vectors from the plan:

| Case | Input | Expected |
|---|---|---|
| Voice | 90 seconds | 1.5 ZAR |
| Data | 1,073,741,824 bytes | the plan says 4 ZAR, but its own formula gives 49 ZAR: confirm in the spec |
| Conversion | 12 ZAR at MRVZAR 2 and WAKMRV 3 | 2 WAK |

If the spec defines the tick pairs the other way round, the conversion inverts. Check this on Day 2, not Day 11."""

INDICATORS = """```
EMA:  k = 2 / (N + 1);  EMA_t = Open_t x k + EMA_(t-1) x (1 - k)     N = 8 and 21
TR_t = max(H_t - L_t, |H_t - C_(t-1)|, |L_t - C_(t-1)|)
ATR  = TR smoothed over N periods
```
The spec says the indicators are based on open price; decision 12 records how the team reads that. Check both against a spreadsheet."""

CDR2_SQL = """Complete PostgreSQL version from the plan (a session is 3 or more consecutive rows on one tower for one msisdn). `record_id` stands for any unique column that breaks ties between equal timestamps; `stg_cdr_data` is a proposed staging model name.
```sql
WITH flagged AS (
  SELECT msisdn, tower_id, event_datetime, record_id,
    CASE WHEN LAG(tower_id) OVER (PARTITION BY msisdn ORDER BY event_datetime, record_id) = tower_id
         THEN 0 ELSE 1 END AS is_new_run
  FROM {{ ref('stg_cdr_data') }}
),
runs AS (
  SELECT *,
    SUM(is_new_run) OVER (PARTITION BY msisdn ORDER BY event_datetime, record_id) AS run_id
  FROM flagged
)
SELECT msisdn, tower_id,
  MIN(event_datetime) AS session_start,
  MAX(event_datetime) AS session_end
FROM runs
GROUP BY msisdn, tower_id, run_id
HAVING COUNT(*) > 2
```"""

HOURLY = """Each hour's cost is converted at that hour's average forex price, then accumulated per user:
```sql
SUM(hourly_cost_wak) OVER (PARTITION BY msisdn ORDER BY hour)
```"""

API_EXAMPLE = """Request:
```
GET /data_usage?msisdn=2712345678&start_time=20240101010203&end_time=20240101010203
```
Response, 200 OK:
```json
{
  "msisdn": "2712345678",
  "start_time": "20240101010203",
  "end_time": "20240101010203",
  "usage": [
    {"category": "data", "usage_type": "video", "total": 12312323, "measure": "bytes", "start_time": "2024-01-01 00:00:00"},
    {"category": "call", "usage_type": "voice", "total": 89, "measure": "seconds", "start_time": "2024-01-01 00:00:00"}
  ]
}
```"""

# ------------------------------------------------- the 15-day grid, verbatim
# Each day: (name, [M1, M2, M3, M4]); each cell: (text, areas, kind)
GRID = [
    ("SETUP", [
        ("Set Docker to 8 to 16 GB RAM and 8 CPUs; fork the repo; confirm wtc_prod access, wal_level and the SFTP login", "infra", "infra"),
        ("Redpanda 3-node cluster with Console, and ScyllaDB, in docker-compose", "infra", "infra"),
        ("Confirm wtc_analytics read and write access and open ports; run docker compose up locally", "infra", "infra"),
        ("Folder structure, base requirements.txt, venv scripts, .env.example, branch rules", "infra", "infra"),
    ]),
    ("CONTRACTS", [
        ("Lock JSON event schemas; publish sample CDR and CDC events", "D1,D2", "infra"),
        ("Lock the ScyllaDB table and key; mock CDR and tick producers", "D3,D4", "code"),
        ("Create raw tables and dedup keys; lock the API response model", "D5,D6", "infra"),
        ("dbt project and profiles.yml for wtc_analytics; run_tests.sh skeleton; shared JSON logging utility", "D7,infra", "infra"),
    ]),
    ("INGEST MVP", [
        ("SFTP poller with paramiko, generator CSV parsing, msisdn-keyed publish", "D1", "code"),
        ("Mock forex tick producer running; consumer reads ticks", "D3", "code"),
        ("FastAPI scaffold on port 18089 with Basic Auth", "D5", "code"),
        ("dbt staging models for raw CDR, CRM and forex; seed sample data", "D7", "dbt"),
    ]),
    ("CDC", [
        ("Register the Debezium connector by script (WAL already enabled); events flow for all three tables", "D2", "code"),
        ("Stream consumer skeleton reading CDR and tick topics (mocks are fine)", "D3", "code"),
        ("Pydantic request and response models, 14-digit timestamps", "D5", "code"),
        ("Staging tests pass on seeded data; PEP8 lint added to run_tests.sh", "D7,infra", "dbt"),
    ]),
    ("GATE 1", [
        ("SFTP rows and CDC events visible in Redpanda Console", "D1,D2,gate", "gate"),
        ("ScyllaDB table queryable from Python; seed script writes sample rows", "D4,gate", "gate"),
        ("API returns static JSON that matches the spec", "D5,gate", "gate"),
        ("run_tests.sh passes on a clean venv; docker compose up works from clean", "infra,gate", "gate"),
    ]),
    ("CORE LOGIC", [
        ("Stateful file cursor; reject path for bad rows; SIGTERM handler", "D1", "code"),
        ("Window and flush loop for CDR topics (under 60 s); SIGTERM flush", "D3", "code"),
        ("Persistence consumer for CDR topics with execute_values and pooled connections", "D6", "code"),
        ("dbt CDR-1: 15 min, 30 min, 1 h rollups", "D7", "dbt"),
    ]),
    ("MATH AND IDEMPOTENCY", [
        ("Exponential backoff (tenacity) for SFTP drops", "D1", "code"),
        ("Billing: voice 1 ZAR per minute by the second, data 49 ZAR per GB by the byte; live WAK conversion", "D3", "code"),
        ("UNIQUE keys and ON CONFLICT DO NOTHING; CRM and forex persistence consumers", "D6", "code"),
        ("dbt CDR-2: tower sessions", "D7", "dbt"),
    ]),
    ("HVS AND CDC", [
        ("CDC updates, deletes and tombstones", "D2", "code"),
        ("Worker upserts aggregated totals into ScyllaDB", "D4", "code"),
        ("API reads the seeded ScyllaDB rows by msisdn and range", "D5", "code"),
        ("dbt CRM-1: flat table with hourly WAK balance at the hour's average rate", "D7", "dbt"),
    ]),
    ("BENCHMARK", [
        ("Unit tests for the SFTP parser and CDC handlers; synthetic load", "D1,D2", "code"),
        ("Benchmark latency and throughput at peak simulated load", "D3", "code"),
        ("Validate msisdn and 14-digit times; switch the API to live worker data", "D5", "code"),
        ("dbt Forex-1: M1, M30, H1 OHLC; EMA-8 and 21; ATR-8 and 21", "D7", "dbt"),
    ]),
    ("GATE 2", [
        ("Every SFTP row and CDC change reaches Redpanda (row counts match the source)", "D1,D2,gate", "gate"),
        ("Totals readable in ScyllaDB within 60 s of event landing, measured", "D3,gate", "gate"),
        ("200, 400, 401 and 404 verified; raw tables filled and replay-safe", "D5,D6,gate", "gate"),
        ("dbt run and dbt test pass with zero errors on all 4 models", "D7,gate", "gate"),
    ]),
    ("MATH AUDIT", [
        ("Check that msisdn partitioning keeps each user's events in order", "D1", "code"),
        ("Audit billing and conversion against the test vectors in section 07", "D3", "code"),
        ("API security and load tests with httpx and pytest", "D5", "code"),
        ("EMA and ATR against a spreadsheet baseline; reconcile one MSISDN across Postgres, ScyllaDB and the API (PROPOSED)", "D7", "dbt"),
    ]),
    ("TEST SUITES", [
        ("tests/test_sftp.py: parsing, validation, dedup, cursor", "D1", "code"),
        ("tests/test_stream.py: windows, WAK rates, replay", "D3", "code"),
        ("tests/test_api.py: schema, auth, status codes; persistence replay", "D5,D6", "code"),
        ("Merge every suite into run_tests.sh; close coverage gaps", "infra", "infra"),
    ]),
    ("OBSERVABILITY", [
        ("JSON logs verified on ingestion and CDC; connector status metric", "D1,D2", "code"),
        ("Prometheus metrics for latency and ScyllaDB write throughput", "D3,D4", "code"),
        ("Request duration and error logging in FastAPI middleware", "D5", "code"),
        ("Grafana dashboard JSON export; alert webhook stubs", "infra", "infra"),
    ]),
    ("GATE 3 AND BUFFER", [
        ("Healthchecks for ingestion containers; fix list from the dry run", "D1,D2,gate", "code"),
        ("Healthchecks; confirm the SIGTERM flush on a live window", "D3,gate", "code"),
        ("deploy.sh, start_all.sh, stop_all.sh; fix list", "infra,gate", "infra"),
        ("Resilience diagram and failure-modes matrix; lead a full dry run from docker compose down -v", "infra,gate", "gate"),
    ]),
    ("DEMO", [
        ("Second clean dry run in the morning, then demo ingestion", "demo", "demo"),
        ("Demo live stream processing and the 60 s SLA", "demo", "demo"),
        ("Demo live REST queries on port 18089 and the raw tables", "demo", "demo"),
        ("Lead the 15 to 20 minute presentation and code walkthrough", "demo", "demo"),
    ]),
]

DAY_NOTES = {
    2: "All four members lock the section 03 decisions on this day (see the decisions issue).",
    5: "**Gate 1, end of Day 5.** Real SFTP and CDC events appear in Redpanda Console, the Day 2 contract is unchanged or every change was agreed, and each member has JSON logging and one passing test.",
    10: "**Gate 2, end of Day 10.** One SFTP file travels all the way to an API response on a clean environment, inside the SLA, and the raw tables and dbt models hold the same data.",
    14: "**Gate 3, end of Day 14.** A full run from `docker compose down -v` succeeds with no manual steps and `run_tests.sh` passes. Day 14 doubles as the buffer for anything that slipped.",
    15: "Full start from `docker compose down -v` with no manual steps (Day 14 and again Day 15).",
}

CELL_EXTRAS = {
    (4, "M3"): API_EXAMPLE,
    (5, "M3"): API_EXAMPLE,
    (7, "M2"): FORMULAS,
    (11, "M2"): FORMULAS,
    (7, "M4"): CDR2_SQL,
    (8, "M4"): HOURLY,
    (9, "M4"): INDICATORS,
    (11, "M4"): INDICATORS,
}

# ------------------------------------------------- section 05 deliverables
EPICS = [
    ("D1", "SFTP to Redpanda", "M1",
     "As the stream worker and the persistence consumers, I want every CDR and voice CSV row published to Redpanda as a stable, keyed JSON event, so that downstream totals are complete and replay-safe.",
     "paramiko `listdir_attr` and `sftp.open`; confluent-kafka message keys, `linger.ms`, `acks`.",
     ["Connect to the SFTP server on port 22 as user cdr_data, with the password read from an environment variable",
      "Poll the cdr_data and cdr_voice directories for new CSV files on a fixed interval",
      "Parse each CSV with a generator, never loading a whole file into memory",
      "Validate the schema (msisdn, tower_id, up and down bytes, datetime, call duration) and send bad rows to a logged reject path (PROPOSED)",
      "Publish JSON to cdr-data-events and cdr-voice-events, keyed by msisdn, with acks=all and linger.ms tuned (start at 100)",
      "Stamp every event with a stable id, file name plus row number (PROPOSED)",
      "Keep a file cursor so processed files are never ingested again",
      "Retry SFTP disconnects with exponential backoff (tenacity)",
      "Parse microsecond timestamps with datetime.fromisoformat or strptime",
      "Tests that mock the SFTP server and the Kafka producer: tests/test_sftp.py"], ""),
    ("D2", "CRM change data capture", "M1",
     "As persistence and dbt, I want every change to accounts, addresses and devices streamed as a change event, so that raw tables and marts reflect current CRM state including deletes.",
     "WAL, replication slots and publications; connector settings `plugin.name`, `slot.name`, `table.include.list`; the Kafka Connect REST endpoint `/connectors/<name>/status`.",
     ["Confirm wal_level=logical on Day 1; changing it needs a Postgres restart",
      "Add the Debezium PostgreSQL connector (pgoutput) to docker-compose",
      "Register the connector with POST /connectors, scripted so it can be repeated",
      "Capture accounts, addresses and devices in schema crm_system",
      "INSERT, UPDATE and DELETE events reach Redpanda; verify them in Redpanda Console",
      "Handle tombstone events and transaction metadata",
      "Integration test: change a row, assert the event arrives; repeat for a delete"], ""),
    ("D3", "Stream worker", "M2",
     "As an API client, I want usage totals priced in WAK within 60 seconds of an event, so that I can query near-real-time usage.",
     "tumbling windows with `collections.defaultdict`, or Faust, Bytewax or PySpark if the team prefers one.",
     ["Consume cdr-data-events, cdr-voice-events and tick-data",
      "Total bytes (up plus down) per msisdn and usage type, and call seconds per msisdn and call type",
      "Price each total in ZAR, then in WAK with the latest ticks (formulas below)",
      "Keep the latest MRVZAR and WAKMRV in memory",
      "Ignore event ids already counted (PROPOSED)",
      "Commit offsets only after the ScyllaDB write",
      "Measure end-to-end latency and keep it under 60 s",
      "On SIGTERM, flush open windows and exit cleanly",
      "Unit tests for cost formulas, currency conversion, window aggregation and replay: tests/test_stream.py"], FORMULAS),
    ("D4", "ScyllaDB high-velocity store", "M2",
     "As the API, I want aggregated totals stored with msisdn as the partition key, so that every query is a fast single-node range read.",
     "cassandra-driver `Cluster()`, prepared statements, why msisdn as the partition key gives single-node reads.",
     ["ScyllaDB (or Cassandra) container with a keyspace",
      "Table with PRIMARY KEY ((msisdn), start_time, category, usage_type)",
      "Upserts of aggregated totals through prepared statements and async execution",
      "Range query by msisdn and time checked for speed on sample MSISDNs",
      "Seed script that writes sample rows for Member 3 (PROPOSED)"], ""),
    ("D5", "Usage REST API", "M3",
     "As an external client, I want a secured GET /data_usage endpoint that returns the exact curriculum JSON, so that I can read a customer's usage between two times.",
     "Pydantic response models, so the schema cannot drift.",
     ["FastAPI service bound to port 18089, exposed in the Dockerfile and the compose service",
      "HTTP Basic Auth with fastapi.security.HTTPBasic and secrets.compare_digest",
      "GET /data_usage with msisdn, start_time, end_time in 14-digit format",
      "Query ScyllaDB by msisdn and time range",
      "Response matches the curriculum JSON exactly: msisdn, start_time, end_time, and usage[] with category, usage_type, total, measure, start_time",
      "Status codes 200, 400, 401 and 404",
      "Convert 20240101010203 to 2024-01-01 01:02:03 and back with strptime",
      "Tests for schema conformance, auth and every status code: tests/test_api.py"], API_EXAMPLE),
    ("D6", "Raw persistence", "M3",
     "As an analyst, I want every raw CDR, CRM and forex event stored exactly once in wtc_analytics, so that dbt models run on complete, deduplicated data.",
     "`ThreadedConnectionPool`, idempotency keys.",
     ["Connect to wtc_analytics with read and write access",
      "Create or verify the raw tables cdr_data, crm_data, forex_data",
      "Persist every CDR row (source decided in section 03, decision 9)",
      "Persist the CRM change topics with operation type and source timestamp",
      "Persist forex ticks",
      "Batch inserts with psycopg2.extras.execute_values or COPY, never single-row inserts; pooled connections",
      "Composite UNIQUE keys and ON CONFLICT DO NOTHING, so replaying a topic adds no rows",
      "Tests that run stream payloads through persistence, including a replay"], ""),
    ("D7", "Prepared layers with dbt", "M4",
     "As an analyst, I want four prepared marts (CDR rollups, tower sessions, customer balances, forex indicators), so that usage and market data can be queried directly.",
     "`date_trunc`, `date_bin`, window functions (`LAG`, running `SUM`). Suggested model names from the Blueprint: cdr_summary_rollups, cdr_tower_sessions, crm_customer_balances, forex_technicals_ohlc.",
     ["dbt project on wtc_analytics, with sources.yml and staging models over the raw tables",
      "CDR-1: rollups at 15 minutes, 30 minutes and 1 hour. Columns: window start, msisdn, call stats by type and volume, data usage by type and volume",
      "CDR-2, tower sessions: more than 2 consecutive interactions with one tower_id form a session. Columns: msisdn, tower_id, session_start, session_end",
      "CRM-1, customer flat table: join user, address and device; hourly running balance in WAK (voice 1 ZAR per minute, data 49 ZAR per GB), converted at the hour's average forex price and accumulated",
      "Forex-1: M1, M30 and H1 open, high, low, close for WAKMRV and MRVZAR; EMA-8 and EMA-21 and ATR-8 and ATR-21, based on open price",
      "dbt tests (unique, not_null, relationships) on every model",
      "dbt run, dbt test and dbt docs generate all succeed"],
     INDICATORS + "\n\n" + CDR2_SQL + "\n\n" + HOURLY),
]

DECISIONS = [
    "1. Topic names, including the CDC prefix (M1): cdr-data-events, cdr-voice-events, tick-data. Set the Debezium topic prefix once, then record the names Redpanda Console shows (the documents show crm.crm_system.*, crm.wtc_prod.* and crm.accounts)",
    "2. API timestamp format (M3): 14 digits, YYYYMMDDHHMMSS, for both start_time and end_time (one document said YYYYMMDD)",
    "3. Meaning of the 60 s SLA (M2): measured from a CDR event landing in Redpanda to its totals being readable from ScyllaDB; log the figure on every flush",
    "4. What start_time means in a ScyllaDB row (M2): read the bucket size from the spec; if it is silent, use 1-hour buckets and document it (the API example returns a row at 00:00:00 for a query at 01:02:03, which suggests bucketed rows)",
    "5. Replay safety and duplicates (M1, M2): D1 stamps every event with a stable id (file name and row number) and D3 ignores ids it has already counted; D3 upserts absolute window totals, never increments, and commits Redpanda offsets only after the ScyllaDB write",
    "6. Late and out-of-order events (M2): windows use event time; the worker flushes every 10 to 15 s and reflushes a window when a late event arrives",
    "7. Forex edge cases (M2): keep the latest tick per pair; with no tick yet, hold the events rather than write a wrong WAK cost; alert when the latest tick is older than a set age",
    "8. Timezone (M1): store and compare all timestamps in UTC; check which zone the SFTP CSVs use",
    "9. Where D6 gets CDR rows (M3): consume the cdr-* topics so each CSV is read once; confirm the spec does not require loading the files directly",
    "10. Dedup keys (M3): derive each table's UNIQUE key from the real CSV columns on Day 2 (the documents give msisdn, event_datetime, tower_id, website_url for data); replay test: row counts are unchanged after a second run",
    "11. Tower session rule (M4): more than 2 consecutive interactions on one tower_id (3 or more), no time-gap limit unless the spec adds one; break ties between equal timestamps with a unique column",
    "12. EMA and ATR details (M4): seed EMA with the first open; how ATR is smoothed, and how 'based on open price' applies to true range, is unclear: confirm in the spec or with a tutor and write the choice into the model docs",
    "13. API status rules (M3): 400 for a missing or malformed parameter or a start after the end, 401 for failed Basic Auth, 404 for a valid request with no rows",
    "14. CDC event handling (M1, M4): store the operation type, source timestamp and row image in crm_data; log tombstones and skip them; dbt derives current state and deletes",
    "15. Debezium and database access (M1): confirm Debezium is required (the Blueprint offers a psycopg2 fallback) and who controls the wtc_prod container; one document marks it read-only, and Debezium needs wal_level=logical, a replication role and a publication",
    "16. Redpanda layout (M2): replication factor 3, at least 3 partitions on CDR topics keyed by msisdn, one consumer group per service",
    "17. Data unit (M2): 1 GB = 1024^3 bytes, as the formulas state; confirm in the spec",
    "Check every name, number and formula in the plan against the official WTC spec (the plan was built from three planning documents, not the spec); when the spec disagrees, change the decisions table rather than the code",
    "Fix the data test vector: 1,073,741,824 bytes is 49 ZAR by the plan's own formula, not the 4 ZAR the plan lists",
]

STANDARDS = [
    "Python 3.10, PEP 8: a lint step in run_tests.sh (flake8 or ruff) (PROPOSED) - All",
    "Unit tests with pytest: tests/test_sftp.py, tests/test_stream.py, tests/test_api.py, plus persistence and CDC tests; one run_tests.sh creates the venv, installs requirements and runs everything - each member; M4 owns the runner",
    "Virtualenv and lifecycle scripts: deploy.sh, start_all.sh, stop_all.sh (handles SIGTERM) - M3, M4",
    "Containers: a Dockerfile per custom service, docker-compose.yml and docker-compose.override.yml - each member; M4 integrates",
    "Machine-parseable JSON logging: python-json-logger (imported as pythonjsonlogger) through one shared utility that every worker uses - M4 writes it; all use it",
    "Metrics graphed in Grafana: Prometheus client or statsd exporter in each service; Grafana dashboard JSON export - M2 latency and ScyllaDB throughput, M3 API, M4 dashboard",
    "Alerts defined, critical ones stubbed: a Python webhook stub for SLA breach, connector down, consumer lag, stale forex tick (last two PROPOSED) - M4",
    "Graceful startup and shutdown: SIGTERM and SIGINT handlers in every long-running service; container healthchecks - each member",
    "Architecture resilience: architecture diagram and failure-modes matrix - M4",
    "Final presentation: 10-slide deck, 15 to 20 minutes, live demo script, rehearsed Q and A - M4 leads; all present",
]

RESILIENCE = [
    "SFTP disconnect or poller crash: retries with exponential backoff; the cursor advances only after a whole file is published; a restart may repeat rows, and stable event ids plus ON CONFLICT DO NOTHING absorb the repeats. SHOW: stop the SFTP container mid-file and restart it",
    "Redpanda node lost: replication factor 3 and acks=all mean no acknowledged event is lost; clients reconnect. SHOW: stop one Redpanda node during a run",
    "Debezium or Kafka Connect down: the replication slot keeps the WAL, so the connector resumes where it stopped; watch slot lag so the WAL cannot fill the disk. SHOW: restart Kafka Connect and show the missed change arrive",
    "Stream worker crash: offsets commit after the ScyllaDB write and totals are upserted as absolutes, so a restart recomputes without double-counting. SHOW: kill the worker, restart it, compare totals",
    "ScyllaDB unavailable: the worker retries with backoff and stops committing offsets; lag grows and the SLA alert fires; Redpanda retains the events. SHOW: pause ScyllaDB briefly",
    "Forex ticks stop (PROPOSED): events are held, not mispriced, and the stale-tick alert fires. SHOW: pause the Forex generator",
    "wtc_analytics unavailable: persistence consumers stop committing offsets; on return they replay, and UNIQUE keys prevent duplicates. SHOW: restart Postgres",
    "API overload: the API is stateless, so run more copies behind a load balancer; each request is a single-partition ScyllaDB read by msisdn. SHOW: the Day 11 load-test numbers",
    "Horizontal scaling (talking point): partitions keyed by msisdn let consumers scale up to the partition count while each user's events stay in order; ScyllaDB scales by adding nodes, the API by adding copies",
    "Partition tolerance (talking point): Redpanda replicates with Raft across 3 nodes and keeps working when one is lost; the demo runs a single ScyllaDB node, so its behaviour in a network split is a design statement, not something shown live",
    "Every mitigation above must exist in code and be demonstrable before it goes on a slide",
]

RISKS = [
    "1. Missing the 60 s SLA (M2): budget the 60 s across poll interval, linger.ms, window flush and ScyllaDB writes on Day 2; log latency per flush; benchmark on Day 9 and measure again at Gate 2",
    "2. Docker cannot run everything (M1, M4): check resources on Day 1; cap ScyllaDB memory and CPU in compose; fall back to splitting services across laptops",
    "3. Contract drift and late integration (M4): lock the contract on Day 2; gates on Days 5, 10 and 14, each with an end-to-end smoke test",
    "4. Wrong math (M2, M4): section 07 test vectors, a spreadsheet check on Day 11, and a reconciliation of one MSISDN across Postgres, ScyllaDB and the API",
    "5. CDC blocked by database setup (M1): check on Day 1, script the connector registration, and use the psycopg2 fallback only if the spec allows it",
    "6. Duplicates or lost events on restart (M1, M2): decision 5 (event ids, absolute upserts, offsets committed after the write) and a replay test in test_stream.py",
    "7. Tests and observability left to the end (M4): write them with each service; Day 12 only closes gaps; Day 14 is buffer",
    "8. Demo failure (M4): dry runs on Days 14 and 15 from a clean environment; pre-loaded data; a recorded run as a backup (PROPOSED)",
]

RULES = [
    "Mock first: every member builds against a mock until Gate 1, so nobody waits on another member",
    "One contract: topic names, event schemas, the ScyllaDB table, the raw Postgres tables and the API response are locked on Day 2; changing one needs all four members",
    "Built in, not bolted on: tests, JSON logs and SIGTERM handling are written with each service, not in Week 3",
    "No secrets in code: credentials live in environment variables (a .env file kept out of Git), never in code or slides",
    "Definition of done: a deliverable is done when its checklist is ticked, its pytest file passes in run_tests.sh, and it writes JSON log lines",
    "One Git feature branch per deliverable; another member reviews every pull request",
    "Any change to a topic, schema or table is announced to all four members before it merges",
    "A 10-minute daily sync: done, next, blocked; the owner of a handoff says when it is ready (PROPOSED)",
    "Each member writes the pytest file and JSON logging for their own services, so Member 4 is not the bottleneck in Week 3",
    "Handoff M1: JSON events on the CDR and CDC topics; others build against sample event files published on Day 2",
    "Handoff M2: the ScyllaDB table the API reads, plus a seed script that writes sample rows; M2 builds against mock CDR and forex tick producers",
    "Handoff M3: the API on port 18089 and the raw tables in wtc_analytics; M3 builds against static mock JSON, then seeded ScyllaDB rows",
    "Handoff M4: prepared_layers, run_tests.sh and deploy.sh, and the final demo; M4 builds against seeded raw staging tables",
]

DEMO_SEGMENTS = [
    "0 to 2, Architecture (M4): the diagram, the three-pipeline split and the main trade-offs",
    "2 to 5, Ingestion (M1): drop a CSV on SFTP and watch events land in Redpanda Console; change a CRM row and show the CDC event",
    "5 to 8, Real-time (M2): worker log with latency per flush; the totals appear in ScyllaDB inside 60 s",
    "8 to 10, API (M3): curl on port 18089 returning 200, 401, 400 and 404",
    "10 to 13, Lakehouse (M3, M4): raw table counts and replay safety, then the dbt models and an EMA and ATR query",
    "13 to 16, Resilience (M4 with M2): kill the stream worker and one Redpanda node; show recovery and unchanged totals",
    "16 to 18, Code quality (M4): run_tests.sh output, JSON logs, the Grafana dashboard and an alert stub firing",
    "18 to 20, Questions (All): the rehearsed answers below",
    "Before the demo: full start from docker compose down -v with no manual steps (Day 14 and again on Day 15)",
    "Before the demo: a sample SFTP file, a CRM change script and the curl commands saved as scripts",
    "Before the demo: terminals, Redpanda Console, Grafana and the slides arranged in the order of the table",
    "Before the demo: a recorded run as a backup (PROPOSED)",
    "Q1 (M2): How is the 60 s SLA measured, and what was the worst case you saw?",
    "Q2 (M1, M2): How do you avoid double-counting when the poller or the worker restarts?",
    "Q3 (M1, M2): Why is msisdn both the Redpanda key and the ScyllaDB partition key?",
    "Q4 (M1): What happens if Debezium is down for an hour?",
    "Q5 (M2, M4): Why price at the latest tick in real time but at the hourly average in dbt?",
    "Q6 (M4): How would the system handle ten times the traffic?",
    "Q7 (All): What would you change with more time?",
]


# ------------------------------------------------------------------- builders
def make_issues(cal, ms):
    out = []

    def add(title, owners, plan, target, ms_key, areas, kind, story="", intro="",
            items=None, extra="", heading="Checklist"):
        out.append({"title": title, "owners": owners, "plan": plan, "target": target,
                    "ms": ms_key, "mtitle": ms[ms_key][0], "areas": areas, "kind": kind,
                    "story": story, "intro": intro, "items": items or [],
                    "extra": extra, "heading": heading})

    # whole-team issues
    add("[ALL] Lock the 17 decisions on Day 2 and check the plan against the official spec",
        ["ALL"], "Day 2 - CONTRACTS", label(cal[2]), "G1", ["infra"], "team",
        intro="The plan's defaults are proposals, not spec text. Lock them on Day 2; when the official spec disagrees, change this table rather than the code.",
        items=DECISIONS)
    add("[ALL] Working rules, team rules and handoffs",
        ["ALL"], "Whole plan", label(cal[1]), "G1", ["infra"], "team", items=RULES)
    add("[ALL] Gate 1 (Day 5): mocks become real events",
        ["ALL"], "Day 5 - GATE 1", label(cal[5]), "G1", ["gate"], "gate",
        items=["Real SFTP and CDC events appear in Redpanda Console",
               "The Day 2 contract is unchanged or every change was agreed",
               "Each member has JSON logging and one passing test"])
    add("[ALL] Gate 2 (Day 10): end to end inside the SLA",
        ["ALL"], "Day 10 - GATE 2", label(cal[10]), "G2", ["gate"], "gate",
        items=["One SFTP file travels all the way to an API response on a clean environment",
               "...inside the SLA (under 60 s)",
               "The raw tables and dbt models hold the same data"])
    add("[ALL] Gate 3 (Day 14): clean-environment run",
        ["ALL"], "Day 14 - GATE 3 AND BUFFER", label(cal[14]), "G3", ["gate"], "gate",
        items=["A full run from docker compose down -v succeeds with no manual steps",
               "run_tests.sh passes",
               "Day 14 doubles as the buffer for anything that slipped"])
    add("[ALL] Engineering standards and grading checklist",
        ["ALL"], "Whole plan", label(cal[14]), "G3", ["infra"], "team",
        intro="Assessors mark engineering maturity as well as the pipeline, so each standard needs a file in the repo that proves it.",
        items=STANDARDS)
    add("[ALL] Top risks: confirm every mitigation is in place",
        ["ALL"], "Whole plan", label(cal[2]), "G1", ["infra"], "team", items=RISKS)
    add("[M4] Resilience: failure-modes matrix, every mitigation demonstrable",
        ["M4", "M2"], "Days 14-15", label(cal[14]), "G3", ["infra", "gate"], "infra",
        intro="Every mitigation must exist in code and be demonstrable before it goes on a slide. Assessors expect failure points, data-loss prevention, horizontal scaling and partition tolerance to be discussed.",
        items=RESILIENCE)
    add("[M4] Final demo plan (about 18 minutes, 15 to 20 minute slot) and rehearsed Q&A",
        ["M4"], "Day 15 - DEMO", label(cal[15]), "DEMO", ["demo"], "demo",
        intro="The demo runs about 18 minutes, leaving up to 2 minutes for questions inside the slot. (Segment end times 8, 16 and 18 were read from the 18-minute total.)",
        items=DEMO_SEGMENTS)

    # section 05 deliverable checklists
    for area, name, owner, story, study, items, extra in EPICS:
        add(f"[{owner}][{area}] Deliverable checklist: {name}", [owner], "Whole plan",
            f"by {label(cal[10])}", "G2", [area, "epic"], "epic",
            story=story, intro=f"**Study first:** {study}", items=items, extra=extra,
            heading="Checklist (from section 05)")

    # the 15-day grid, every cell
    for n, (dayname, cells) in enumerate(GRID, start=1):
        for member, (text, areas, kind) in zip(MEMBERS, cells):
            parts = [p.strip() for p in text.split("; ")]
            add(f"[Day {n}][{member}] {text}", [member], f"Day {n} - {dayname}", label(cal[n]),
                day_ms(n), [a for a in areas.split(",")], kind,
                intro=DAY_NOTES.get(n, ""), items=parts,
                extra=CELL_EXTRAS.get((n, member), ""), heading="Task")
    titles = [i["title"] for i in out]
    assert len(titles) == len(set(titles)), "duplicate issue titles"
    return out


def issue_labels(i):
    labels = ["team" if o == "ALL" else o for o in i["owners"]]
    for a in i["areas"]:
        if a not in labels:
            labels.append(a)
    return labels


def build_body(i):
    p = [f"**Owner:** {', '.join(i['owners'])} | **Plan day:** {i['plan']} | "
         f"**Target:** {i['target']} | **Milestone:** {i['mtitle']}", ""]
    if i["story"]:
        p += ["### User story", i["story"], ""]
    if i["intro"]:
        p += [i["intro"], ""]
    if i["items"]:
        p += [f"### {i['heading']}"] + [f"- [ ] {x}" for x in i["items"]] + [""]
    if i["extra"]:
        p += ["### Reference from the plan", i["extra"], ""]
    p.append(DOD[i["kind"]])
    return "\n".join(p)


def gh(*args, stdin=None, check=True):
    r = subprocess.run(["gh", *args], input=stdin, capture_output=True, text=True)
    if check and r.returncode != 0:
        sys.exit(f"gh {' '.join(args[:3])} failed:\n{r.stderr.strip()}")
    return r


def parse_assignees(text):
    out = {}
    for part in filter(None, (text or "").split(",")):
        k, _, v = part.partition("=")
        if k and v:
            out[k.strip().upper()] = v.strip()
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", required=True, help="OWNER/REPO (your fork)")
    ap.add_argument("--apply", action="store_true", help="actually create things (default: dry run)")
    ap.add_argument("--calendar", choices=["compressed", "plan"], default="compressed")
    ap.add_argument("--assign", default="", help="e.g. M1=alice,M2=bob,M3=carol,M4=dave")
    ap.add_argument("--project-owner", help="owner of a GitHub Project (v2) to add issues to")
    ap.add_argument("--project-number", type=int, help="number of that Project")
    ap.add_argument("--limit", type=int, default=0, help="only create the first N issues (to try it out)")
    ap.add_argument("--preview", type=int, default=0, metavar="N", help="dry run: print the body of issue N (1-based)")
    args = ap.parse_args()

    cal = calendar(args.calendar)
    ms = milestones(cal)
    assignees = parse_assignees(args.assign)
    all_issues = make_issues(cal, ms)
    issues = all_issues[: args.limit] if args.limit else all_issues

    if not args.apply:
        print(f"DRY RUN for {args.repo} (calendar: {args.calendar}). Nothing will be created; add --apply.\n")
        print("Plan day -> date: " + ", ".join(f"{n}={label(cal[n])}" for n in range(1, 16)) + "\n")
        counts = {}
        for k, i in enumerate(issues, start=1):
            print(f"{k:>3}. {i['target']:<14} {i['title']}  [{', '.join(issue_labels(i))}]")
            for o in i["owners"]:
                counts[o] = counts.get(o, 0) + 1
        print(f"\n{len(issues)} issues, {len(ms)} milestones, {len(LABELS)} labels")
        print("Per owner:", ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
        if args.preview:
            print(f"\n--- body of issue {args.preview} ---\n")
            print(build_body(issues[args.preview - 1]))
        return

    repo = args.repo
    gh("repo", "edit", repo, "--enable-issues", check=False)  # forks have Issues off by default

    for name, (color, desc) in LABELS.items():
        gh("label", "create", name, "--repo", repo, "--color", color, "--description", desc, "--force")
    print(f"labels ready ({len(LABELS)})")

    existing_ms = set(gh("api", f"repos/{repo}/milestones?state=all&per_page=100",
                         "--paginate", "--jq", ".[].title").stdout.splitlines())
    for title, due, desc in ms.values():
        if title in existing_ms:
            continue
        gh("api", f"repos/{repo}/milestones", "-X", "POST", "-f", f"title={title}",
           "-f", f"description={desc}", "-f", f"due_on={due.isoformat()}T12:00:00Z")
        print(f"milestone created: {title}")

    existing = set(gh("issue", "list", "--repo", repo, "--state", "all", "--limit", "1000",
                      "--json", "title", "--jq", ".[].title").stdout.splitlines())
    created = skipped = 0
    for i in issues:
        if i["title"] in existing:
            skipped += 1
            continue
        cmd = ["issue", "create", "--repo", repo, "--title", i["title"],
               "--body-file", "-", "--milestone", i["mtitle"]]
        for lab in issue_labels(i):
            cmd += ["--label", lab]
        for o in i["owners"]:
            if assignees.get(o):
                cmd += ["--assignee", assignees[o]]
        url = gh(*cmd, stdin=build_body(i)).stdout.strip()
        created += 1
        print(f"created: {url}")
        if args.project_owner and args.project_number:
            gh("project", "item-add", str(args.project_number), "--owner", args.project_owner,
               "--url", url, check=False)
        time.sleep(1)  # stay clear of GitHub's secondary rate limit
    print(f"\ndone: {created} created, {skipped} already existed")


if __name__ == "__main__":
    main()
