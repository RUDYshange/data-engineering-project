"""Seed and verify subscriber usage rows in ScyllaDB for Gate 1 & API."""

from __future__ import annotations

import argparse
import os
from datetime import datetime, timezone
from pathlib import Path

from cassandra.cluster import Cluster

from hvs.billing import (
    GIB_BYTES,
    calculate_data_cost_zar,
    calculate_voice_cost_zar,
    convert_zar_to_wak,
)
from shared.json_logging import get_json_logger

logger = get_json_logger(__name__)

SCHEMA_FILE = Path(__file__).with_name("init_scylla.cql")

SAMPLE_ROWS = [
    {
        "msisdn": "2712345678",
        "start_time": datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
        "category": "data",
        "usage_type": "video",
        "raw_total": GIB_BYTES,
        "raw_measure": "bytes",
        "zar_total": calculate_data_cost_zar(GIB_BYTES // 2, GIB_BYTES // 2),
        "wak_total": convert_zar_to_wak(49.0, mrv_zar=2.0, wak_mrv=3.5),
    },
    {
        "msisdn": "2712345678",
        "start_time": datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
        "category": "call",
        "usage_type": "voice",
        "raw_total": 90,
        "raw_measure": "seconds",
        "zar_total": calculate_voice_cost_zar(90),
        "wak_total": convert_zar_to_wak(1.5, mrv_zar=2.0, wak_mrv=3.0),
    },
    {
        "msisdn": "2712345678",
        "start_time": datetime(2024, 1, 1, 1, 0, 0, tzinfo=timezone.utc),
        "category": "data",
        "usage_type": "video",
        "raw_total": 987654,
        "raw_measure": "bytes",
        "zar_total": calculate_data_cost_zar(493827, 493827),
        "wak_total": convert_zar_to_wak(
            calculate_data_cost_zar(493827, 493827), mrv_zar=2.0, wak_mrv=3.5
        ),
    },
    {
        "msisdn": "27820000001",
        "start_time": datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
        "category": "data",
        "usage_type": "video",
        "raw_total": GIB_BYTES,
        "raw_measure": "bytes",
        "zar_total": calculate_data_cost_zar(GIB_BYTES // 2, GIB_BYTES // 2),
        "wak_total": convert_zar_to_wak(49.0, mrv_zar=2.0, wak_mrv=3.5),
    },
]


def ensure_schema(session, schema_path: Path = SCHEMA_FILE) -> None:
    """Apply CQL DDL statements idempotently before seeding."""
    raw_cql = schema_path.read_text(encoding="utf-8")
    lines = [
        line for line in raw_cql.splitlines()
        if not line.strip().startswith("--")
    ]
    statements = [
        stmt.strip()
        for stmt in "\n".join(lines).split(";")
        if stmt.strip()
    ]
    for stmt in statements:
        session.execute(stmt)


def seed_rows(hosts: list[str], port: int = 9042) -> int:
    """Ensure schema exists and upsert deterministic sample rows."""
    cluster = Cluster(hosts, port=port)
    try:
        session = cluster.connect()
        ensure_schema(session)
        session.set_keyspace("wtc_hvs")
        stmt = session.prepare(
            """
            INSERT INTO subscriber_usage (
                msisdn, start_time, category, usage_type,
                total, measure, raw_total, raw_measure,
                zar_total, wak_total, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """
        )
        now = datetime.now(timezone.utc)
        for row in SAMPLE_ROWS:
            session.execute(
                stmt,
                (
                    row["msisdn"],
                    row["start_time"],
                    row["category"],
                    row["usage_type"],
                    row["wak_total"],
                    "WAK",
                    row["raw_total"],
                    row["raw_measure"],
                    row["zar_total"],
                    row["wak_total"],
                    now,
                ),
            )
    finally:
        cluster.shutdown()
    logger.info(
        "Seeded ScyllaDB sample usage rows",
        extra={"count": len(SAMPLE_ROWS)},
    )
    return len(SAMPLE_ROWS)


def query_sample_usage(
    hosts: list[str],
    port: int = 9042,
    msisdn: str = "2712345678",
    start_time: datetime | None = None,
    end_time: datetime | None = None,
) -> list[dict]:
    """Run a prepared range query by msisdn and start_time window."""
    if start_time is None:
        start_time = datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    if end_time is None:
        end_time = datetime(2024, 1, 1, 23, 59, 59, tzinfo=timezone.utc)

    cluster = Cluster(hosts, port=port)
    try:
        session = cluster.connect("wtc_hvs")
        stmt = session.prepare(
            """
            SELECT msisdn, start_time, category, usage_type,
                   total, measure, raw_total, raw_measure,
                   zar_total, wak_total
            FROM subscriber_usage
            WHERE msisdn = ? AND start_time >= ? AND start_time <= ?
            """
        )
        rows = list(session.execute(stmt, (msisdn, start_time, end_time)))
    finally:
        cluster.shutdown()

    results = [
        {
            "msisdn": r.msisdn,
            "start_time": r.start_time.isoformat(),
            "category": r.category,
            "usage_type": r.usage_type,
            "total": r.total,
            "measure": r.measure,
            "raw_total": r.raw_total,
            "raw_measure": r.raw_measure,
            "zar_total": r.zar_total,
            "wak_total": r.wak_total,
        }
        for r in rows
    ]
    logger.info(
        "Queried ScyllaDB sample usage rows",
        extra={"msisdn": msisdn, "row_count": len(results), "rows": results},
    )
    return results


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Seed ScyllaDB sample rows and verify prepared query."
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Run prepared range queries after seeding and log results.",
    )
    parser.add_argument(
        "--msisdn",
        action="append",
        default=None,
        help="Sample MSISDN(s) to query when --verify is passed.",
    )
    args = parser.parse_args()

    scylla_hosts = [
        h.strip()
        for h in os.getenv("SCYLLA_HOSTS", "localhost").split(",")
        if h.strip()
    ]
    scylla_port = int(os.getenv("SCYLLA_PORT", "9042"))
    seed_rows(scylla_hosts, scylla_port)
    if args.verify:
        targets = args.msisdn or ["2712345678", "27820000001"]
        for msisdn in targets:
            query_sample_usage(scylla_hosts, scylla_port, msisdn=msisdn)


if __name__ == "__main__":
    main()
