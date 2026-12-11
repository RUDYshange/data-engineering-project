"""Day 9 load generator: publish many fresh CDR events at a set rate.

Unlike hvs.mocks.mock_cdr_producer (fixed 2024 file names and times),
every run uses new file names and 'now' timestamps, so events are new
and the SLA figures are meaningful.
"""

from __future__ import annotations

import argparse
import os
import random
import time
from datetime import datetime, timezone

from hvs.mocks.mock_cdr_producer import (
    CALL_TYPES,
    DATA_TOPIC,
    DATA_TYPES,
    DEFAULT_BROKERS,
    VOICE_TOPIC,
    _utc_micro_iso,
    build_producer,
)
from shared.json_logging import get_json_logger

logger = get_json_logger(__name__)


def build_event(kind: str, source_file: str, row: int, msisdn: str,
                rng: random.Random, now: datetime) -> dict:
    if kind == "data":
        fields = {
            "msisdn": msisdn,
            "tower_id": rng.randint(1, 2000),
            "up_bytes": rng.randint(100_000, 1_000_000),
            "down_bytes": rng.randint(100_000, 1_000_000),
            "data_type": rng.choice(DATA_TYPES),
            "event_datetime": _utc_micro_iso(now),
        }
    else:
        fields = {
            "msisdn": msisdn,
            "tower_id": rng.randint(1, 2000),
            "call_type": rng.choice(CALL_TYPES),
            "call_duration_sec": rng.randint(1, 1800),
            "start_time": _utc_micro_iso(now),
        }
    return {
        "event_id": f"{source_file}:{row}",
        "source_file": source_file,
        "row_number": row,
        "data": fields,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="CDR load generator.")
    parser.add_argument("--events", type=int, default=1000,
                        help="Total events (split between data and voice).")
    parser.add_argument("--rate", type=float, default=100.0,
                        help="Events per second (0 = as fast as possible).")
    parser.add_argument("--msisdns", type=int, default=200,
                        help="Distinct subscribers.")
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()

    brokers = [
        b.strip()
        for b in os.getenv("REDPANDA_BROKERS", DEFAULT_BROKERS).split(",")
        if b.strip()
    ]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    rng = random.Random(args.seed)
    msisdns = [f"2782{i:07d}" for i in range(args.msisdns)]
    producer = build_producer(brokers)
    started = time.monotonic()
    try:
        for i in range(1, args.events + 1):
            kind = "data" if i % 2 else "voice"
            topic = DATA_TOPIC if kind == "data" else VOICE_TOPIC
            source_file = f"load_{kind}_{stamp}.csv"
            msisdn = rng.choice(msisdns)
            event = build_event(
                kind, source_file, i, msisdn, rng, datetime.now(timezone.utc)
            )
            producer.send(topic, key=msisdn, value=event)
            if args.rate > 0:
                due = started + i / args.rate
                delay = due - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
        producer.flush(timeout=30)
    finally:
        producer.close()
    elapsed = time.monotonic() - started
    logger.info(
        "Load run finished",
        extra={
            "events": args.events,
            "elapsed_sec": round(elapsed, 2),
            "achieved_rate": round(args.events / elapsed, 1),
        },
    )


if __name__ == "__main__":
    main()
