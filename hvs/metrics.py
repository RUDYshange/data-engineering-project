"""Prometheus metrics for the stream worker (plan Day 13).

If prometheus_client is not installed the metrics become no-ops, so the
worker and its unit tests still run.
"""

from __future__ import annotations

import os

from shared.json_logging import get_json_logger

logger = get_json_logger(__name__)

try:
    from prometheus_client import Counter, Gauge, Histogram, start_http_server
except ImportError:  # pragma: no cover - exercised only without the library

    class _Noop:
        def __init__(self, *_a, **_k) -> None:
            pass

        def inc(self, *_a, **_k) -> None:
            return None

        def set(self, *_a, **_k) -> None:
            return None

        def observe(self, *_a, **_k) -> None:
            return None

    Counter = Gauge = Histogram = _Noop  # type: ignore[assignment,misc]
    start_http_server = None  # type: ignore[assignment]

_LATENCY_BUCKETS_MS = (
    10, 50, 100, 250, 500, 1_000, 2_500, 5_000, 10_000, 30_000, 60_000,
    120_000,
)

EVENTS_CONSUMED = Counter(
    "hvs_cdr_events_consumed_total", "CDR events read from Redpanda"
)
FLUSHES = Counter("hvs_flushes_total", "Successful flushes to ScyllaDB")
ROWS_WRITTEN = Counter(
    "hvs_scylla_rows_written_total", "Usage rows upserted into ScyllaDB"
)
SINK_FAILURES = Counter(
    "hvs_scylla_write_failures_total",
    "Flushes where the ScyllaDB write failed",
)
LATE_EVENTS = Counter(
    "hvs_late_events_total", "Events that re-opened an already flushed window"
)
SLA_BREACHES = Counter(
    "hvs_sla_breaches_total", "Flushes slower than the 60 second SLA"
)
FLUSH_LATENCY_MS = Histogram(
    "hvs_flush_latency_ms",
    "Redpanda record time to ScyllaDB write, worst bucket per flush",
    buckets=_LATENCY_BUCKETS_MS,
)
HELD_BUCKETS = Gauge(
    "hvs_held_buckets", "Buckets held because a forex tick is missing"
)
LAST_FLUSH_TS = Gauge(
    "hvs_last_flush_timestamp_seconds", "Unix time of the last good flush"
)


def start_metrics_server() -> None:
    """Serve /metrics on METRICS_PORT (default 8000; 0 turns it off)."""
    port = int(os.getenv("METRICS_PORT", "8000"))
    if port <= 0 or start_http_server is None:
        logger.info("Metrics endpoint disabled")
        return
    start_http_server(port)
    logger.info("Metrics endpoint started", extra={"port": port})
