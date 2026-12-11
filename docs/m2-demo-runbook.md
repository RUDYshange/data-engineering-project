# M2 Demo Runbook: Real-time segment (about 4 minutes)

Slot: 5 to 8 minutes of the demo. Run everything from the repo root.

## Before the demo (once)

```bash
docker compose down -v
docker compose up -d --build
docker compose ps                 # stream-worker should become healthy
docker compose logs topics-init   # topics created, no manual step
```

Open Redpanda Console (port 18084), a terminal with the worker log, and a terminal for `cqlsh`.

## Script

1. **Say it in one sentence.** An event lands in Redpanda, the worker prices it in WAK and writes it to ScyllaDB, and the API reads it within 60 seconds.
2. **Send load and show the log.**
   ```bash
   python -m hvs.mocks.mock_forex_producer
   python -m hvs.benchmark.load_cdr --events 300 --rate 50
   docker compose logs -f --no-log-prefix stream-worker | grep "Flushed stream aggregation batch"
   ```
   Point at `sla_elapsed_ms`.
3. **Show the rows.**
   ```bash
   docker exec scylladb cqlsh -e "SELECT msisdn,category,usage_type,raw_total,zar_total,wak_total FROM wtc_hvs.subscriber_usage LIMIT 8;"
   ```
   The golden subscriber `27820000001` has 1 GiB = 49 ZAR.
4. **Show the SLA numbers** from `docs/benchmark.md`: median 30 to 98 ms, worst 8.9 s, limit 60 s.
5. **Kill the worker and recover.**
   ```bash
   docker exec scylladb cqlsh -e "SELECT * FROM wtc_hvs.subscriber_usage;" > before.txt
   docker compose restart stream-worker
   sleep 40
   docker exec scylladb cqlsh -e "SELECT * FROM wtc_hvs.subscriber_usage;" > after.txt
   diff before.txt after.txt && echo "TOTALS UNCHANGED"
   ```
6. **Metrics (if asked):** `curl -s localhost:18090/metrics | grep hvs_`.

## If something fails live

- No rows appear: check `docker compose ps`. If `stream-worker` is not healthy, `docker compose logs --tail 40 stream-worker`.
- "Holding events until both MRVZAR and WAKMRV ticks arrive": run the forex producer.
- A giant `sla_elapsed_ms` after a restart is backlog being re-read, not a breach.
- Fall back to the saved screenshots and the output in `docs/benchmark.md`.

## Likely questions

- **How is the 60 s SLA measured?** From the Redpanda record timestamp to the ScyllaDB write, logged on every flush. Worst case measured: 8.9 s.
- **How do you avoid double counting on restart?** Events carry a stable `event_id`, the worker ignores ids it has seen, and it writes absolute totals, never increments. Offsets are committed only after a good write.
- **Why msisdn as both key and partition key?** One subscriber's events stay in order on one partition, and one ScyllaDB partition answers the API's query.
- **Why price at the latest tick here and at the hourly average in dbt?** The stream needs an answer now. dbt can wait for the full hour.
- **Weak spots:** memory grows because buckets are never evicted; about one write per event under load; single-node ScyllaDB.

## Real-path proof (SFTP file to API)
1. Pick a row: `head -2 volumes/data/sftp/home/cdr_data/sftp/cdr_voice/<file>.csv`
2. Sum it by hand (rows with the same msisdn, hour and call_type) using the check script.
3. Call the API for that msisdn and date; `total` for that hour equals the sum, `measure` is `seconds`.
4. Preflight: `docker compose ps` must show `sftp` and `stream-worker` Up/healthy.
