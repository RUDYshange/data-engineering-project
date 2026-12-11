# Stream Worker Benchmark (D3, plan Day 9 and Day 10)

Owner: M2. Run: Sat 5 Dec 2026, 19:40 to 19:43 (SAST), `main` plus the worker container.

## What was measured

`sla_elapsed_ms` is the time from a CDR record landing in Redpanda to its totals being written to ScyllaDB. The worker logs it on every flush (decision 3). `scripts/summarize_sla.py` reads those log lines.

Setup: one laptop, Docker (podman), 3 Redpanda brokers, 1 ScyllaDB node, the worker in its own container. Load came from one producer on the host.

## Results

| Rate (events/s) | Events | Flushes | Buckets written | Median | p95 | Max | Under 60 s |
|---|---|---|---|---|---|---|---|
| 50 | 3000 | 1407 | 2922 | 30 ms | 88 ms | 8,947 ms | yes |
| 100 | 3000 | 937 | 2995 | 63 ms | 100 ms | 573 ms | yes |
| 200 (199.8 achieved) | 3000 | 360 | 2986 | 98 ms | 126 ms | 636 ms | yes |

Worst case seen: 8.9 s, against the 60 s limit.

## How to read it

- A bucket that is new is written on the 10 s timer, so the first event of a new bucket can wait up to about 10 s. That is consistent with the 8.9 s maximum at 50 events/s.
- An event that lands in a bucket that was already written counts as a late event and triggers an immediate flush. The load generator reuses a small set of subscribers, so most events took this path. That is why the median is in milliseconds, not seconds.
- Cost of that choice: roughly one ScyllaDB write per event (buckets written is close to the event count). It buys low latency at the price of more writes. If write load matters, raise the flush interval or batch late flushes.
- Median rises with rate (30 to 98 ms) because each batch carries more rows, but p95 stays near 126 ms at 200 events/s.

## Limits of this test

- 3,000 events per rate from one producer. It shows the worker keeps up with 200 events/s, not where it breaks. Next step if time allows: 500 and 1000 events/s.
- ScyllaDB runs in developer mode with 400 MB and one core, so production numbers would differ.
- Buckets and event-id sets are never evicted, so memory grows over a long run.
- A restart rebuilds from the earliest offsets, so the first flush after a restart logs a very large `sla_elapsed_ms` for old events. That is the backlog being re-read, not a real breach.

## Restart test

ScyllaDB totals were captured, the worker was restarted (SIGTERM, then start), and the totals were captured again. `before.txt` and `after.txt` were identical (18 rows). Result: restart is safe, with no double counting and no lost rows.

## Re-run

```bash
for RATE in 50 100 200; do
  T=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  python -m hvs.benchmark.load_cdr --events 3000 --rate $RATE
  sleep 20
  echo "== rate $RATE =="
  docker compose logs --no-log-prefix --since "$T" stream-worker 2>/dev/null \
    | grep '"Flushed stream aggregation batch"' | python scripts/summarize_sla.py
done
```
