# Day 14 Resilience and Dry-Run Evidence

## Resilience diagram

```mermaid
flowchart LR
    SFTP[SFTP CDR files] --> CDRP[CDR poller]
    CRM[PostgreSQL CRM] -->|Debezium / CDC| CONNECT[Kafka Connect]
    FOREX[Forex generator] --> RP0[Redpanda topics]
    CDRP --> RP0
    CONNECT --> RP0

    RP0 --> WORKER[HVS stream worker]
    WORKER -->|absolute upserts| SCYLLA[(ScyllaDB)]
    SCYLLA --> API[Usage API]
    RP0 --> PERSIST[Persistence consumers]
    PERSIST --> PG[(PostgreSQL analytics)]

    WORKER --> PROM[Prometheus]
    PROM --> GRAF[Grafana]
```

## Failure-modes matrix

| Failure | Detection | Isolation / recovery | Data safety | Operator action |
|---|---|---|---|---|
| Docker Compose first startup | Container health checks and service dependencies | Services start in dependency order; Redpanda topics are initialized before the worker | Named volumes preserve state; `down -v` is the explicit clean reset | Run `docker compose up -d --build`, then `docker compose ps` |
| Postgres unavailable | Postgres health check; dependent services wait | Debezium, CRM consumers, CDR poller, and API wait or retry where configured | Raw tables and migrations remain persistent in the Postgres volume | Restore Postgres, then restart dependent services |
| ScyllaDB unavailable | ScyllaDB health check; API/worker dependency checks | Worker does not commit offsets after a failed flush; API can report service degradation | In-memory buckets retain pending totals until a successful write | Restore ScyllaDB, wait for health, restart/replay if needed |
| Redpanda unavailable or broker loss | Broker health checks and client/consumer errors | Replicated topics and separate consumer groups reduce single-broker impact | Stable `event_id`, absolute upserts, and offset commit after flush prevent replay double-counting | Restore the broker cluster and let consumers resume |
| Missing forex pair tick | Worker holds CDR windows | Worker does not commit offsets while both required pair ticks are absent | No partial CDR pricing is committed | Restart forex generator or verify `tick-data` |
| Stale forex tick | Warning and stale threshold (`300` seconds) | Worker continues according to current latest-tick policy and exposes metrics | Window remains replayable; stale value is logged as a warning | Check forex producer and Redpanda |
| SFTP outage or missing file | Poller log and polling loop | Poller keeps the local poll state and retries on the next interval | Filenames and row positions generate stable `event_id` values | Restore SFTP and re-run the poll interval |
| Duplicate CDR event | Consumer deduplication and database upsert/conflict handling | Duplicate IDs are ignored or treated as idempotent upserts | Absolute totals prevent accumulation | No action unless duplicates indicate source corruption |
| Stream worker restart | Docker restart policy and heartbeat health check | Worker re-reads topics when rebuild mode is enabled; offsets remain commit-gated | Seen IDs and absolute writes make replay safe | Restart with `docker compose restart stream-worker` |
| API cannot reach ScyllaDB | API health/error response and connection diagnostics | API does not return false success when storage is unavailable | Source data remains in ScyllaDB/Postgres | Restore ScyllaDB and verify API environment |
| Prometheus scrape failure | Prometheus target health | Grafana may retain its last successful metrics | Monitoring loss does not alter application data | Verify `stream-worker:8000/metrics` and the Prometheus target |
| Grafana unavailable | Grafana health endpoint and container status | Prometheus continues scraping independently | Metrics and application data are unaffected | Restart Grafana; datasource is provisioned automatically |

## Clean dry-run procedure

```powershell
python generate_sftp_config.py
docker compose down -v
docker compose up -d --build
docker compose ps -a
curl.exe -i -u "replace_with_your_api_username:replace_with_your_api_password" http://localhost:18089/health
curl.exe -sS http://localhost:18090/metrics | Select-String "hvs_"
curl.exe -sS http://localhost:19090/-/healthy
curl.exe -sS http://localhost:13000/api/health
bash ./run_tests.sh
```

The test run must pass with no application containers replaced manually and no
database, topic, or SFTP configuration restored from a backup.

## Captured clean-run evidence

Observed after `docker compose down -v` followed by `docker compose up -d --build`:

```text
postgres:         Up (healthy)
redpanda-0:       Up (healthy)
redpanda-1:       Up (healthy)
redpanda-2:       Up (healthy)
scylladb:         Up (healthy)
stream-worker:    Up (healthy)
usage-api:        Up
prometheus:       Up
grafana:          Up
topics-init:      Exited (0)

API /health:       HTTP 200
Prometheus health: HTTP 200
Grafana health:    HTTP 200
```

The Prometheus `hvs-stream-worker` target was reported `up`.

`bash ./run_tests.sh` result:

```text
141 passed, 1 skipped, 1 deprecation warning
```
