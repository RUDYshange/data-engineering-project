"""Member 2 (D4): write flushed usage totals to ScyllaDB (absolute upserts)."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any

from shared.json_logging import get_json_logger

logger = get_json_logger(__name__)

KEYSPACE = "wtc_hvs"
INSERT_CQL = """
INSERT INTO subscriber_usage (
    msisdn, start_time, category, usage_type,
    total, measure, raw_total, raw_measure,
    zar_total, wak_total, updated_at
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""


class ScyllaUsageSink:
    """Callable sink for StreamWorkerSkeleton.

    Each row holds the absolute total of one window, so writing it twice
    is harmless (Decision 5). Any failure raises, which tells the worker
    to keep its buckets dirty and not commit offsets.
    """

    def __init__(
        self,
        hosts: list[str] | None = None,
        port: int | None = None,
        session: Any = None,
    ) -> None:
        self.hosts = hosts or [
            h.strip()
            for h in os.getenv("SCYLLA_HOSTS", "localhost").split(",")
            if h.strip()
        ]
        self.port = port or int(os.getenv("SCYLLA_PORT", "9042"))
        self._cluster: Any = None
        self._session = session
        self._stmt: Any = None

    def connect(self) -> None:
        """Connect, create the schema if needed and prepare the INSERT."""
        if self._session is None:
            from cassandra.cluster import Cluster

            from hvs.schema.seed_scylla import ensure_schema

            self._cluster = Cluster(self.hosts, port=self.port)
            self._session = self._cluster.connect()
            ensure_schema(self._session)
            self._session.set_keyspace(KEYSPACE)
        self._stmt = self._session.prepare(INSERT_CQL)
        logger.info(
            "Connected to ScyllaDB",
            extra={"hosts": self.hosts, "port": self.port},
        )

    def close(self) -> None:
        if self._cluster is not None:
            self._cluster.shutdown()
            self._cluster = None

    def __call__(self, rows: list[dict[str, Any]]) -> None:
        if self._stmt is None:
            self.connect()
        now = datetime.now(timezone.utc)
        futures = [
            self._session.execute_async(
                self._stmt,
                (
                    r["msisdn"],
                    datetime.fromisoformat(r["start_time"]),
                    r["category"],
                    r["usage_type"],
                    r["wak_total"],
                    "WAK",
                    r["raw_total"],
                    r["raw_measure"],
                    r["zar_total"],
                    r["wak_total"],
                    now,
                ),
            )
            for r in rows
        ]
        for future in futures:
            future.result()
        logger.info(
            "Upserted usage totals to ScyllaDB",
            extra={"row_count": len(rows)},
        )
