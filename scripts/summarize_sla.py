"""Summarise worker JSON logs: python scripts/summarize_sla.py < worker.log

Reads the 'Flushed stream aggregation batch' lines and prints flush
count, bucket count and median / p95 / max of sla_elapsed_ms.
"""

from __future__ import annotations

import json
import statistics
import sys


def summarize(lines) -> dict:
    slas: list[int] = []
    buckets = 0
    flushes = 0
    for line in lines:
        line = line.strip()
        if "Flushed stream aggregation batch" not in line:
            continue
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        flushes += 1
        buckets += int(rec.get("bucket_count", 0))
        if rec.get("sla_elapsed_ms") is not None:
            slas.append(int(rec["sla_elapsed_ms"]))
    slas.sort()
    out = {"flushes": flushes, "buckets_flushed": buckets}
    if slas:
        out.update(
            {
                "median_ms": int(statistics.median(slas)),
                "p95_ms": slas[min(len(slas) - 1, int(len(slas) * 0.95))],
                "max_ms": slas[-1],
                "under_60s": slas[-1] <= 60_000,
            }
        )
    return out


def main() -> None:
    print(json.dumps(summarize(sys.stdin), indent=2))


if __name__ == "__main__":
    main()
