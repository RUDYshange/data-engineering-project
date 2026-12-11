"""Deterministic mock Forex tick producer for pre-Gate-1 development."""

from __future__ import annotations

import argparse
import json
import os
import random
import time
from datetime import datetime, timedelta, timezone

from kafka import KafkaProducer

from shared.json_logging import get_json_logger

logger = get_json_logger(__name__)

DEFAULT_BROKERS = "localhost:19092,localhost:29092,localhost:39092"
TICK_TOPIC = os.getenv("TICK_TOPIC", "tick-data")
PAIRS = ("MRVZAR", "WAKMRV")


def build_producer(brokers: list[str]) -> KafkaProducer:
    return KafkaProducer(
        bootstrap_servers=brokers,
        key_serializer=lambda k: k.encode("utf-8"),
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
        acks="all",
        linger_ms=int(os.getenv("KAFKA_LINGER_MS", "20")),
    )


def generate_tick(
    pair_name: str,
    tick_dt: datetime,
    rng: random.Random,
    fixed_rates: bool,
) -> dict:
    if fixed_rates:
        bid_price = 2.0000 if pair_name == "MRVZAR" else 3.0000
        spread = 0.0200
    else:
        bid_price = round(rng.uniform(1.0, 2.0), 4)
        spread = round(rng.uniform(0.01, 0.05), 4)

    ask_price = round(bid_price + spread, 4)
    return {
        "timestamp": tick_dt.strftime("%Y-%m-%d %H:%M:%S.%f"),
        "pair_name": pair_name,
        "bid_price": bid_price,
        "ask_price": ask_price,
        "spread": spread,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Mock Forex tick producer for Redpanda."
    )
    parser.add_argument(
        "--count", type=int, default=10, help="Ticks per currency pair."
    )
    parser.add_argument(
        "--seed", type=int, default=27418001, help="Deterministic RNG seed."
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=0.0,
        help="Delay (s) between ticks.",
    )
    parser.add_argument(
        "--fixed-rates",
        action="store_true",
        help="Emit constant MRVZAR (2.00) and WAKMRV (3.00) bid rates.",
    )
    args = parser.parse_args()

    brokers = [
        b.strip()
        for b in os.getenv("REDPANDA_BROKERS", DEFAULT_BROKERS).split(",")
        if b.strip()
    ]
    rng = random.Random(args.seed)
    tick_dt = datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc)

    producer = build_producer(brokers)
    try:
        for _ in range(args.count):
            tick_dt = tick_dt + timedelta(milliseconds=500)
            for pair in PAIRS:
                tick = generate_tick(pair, tick_dt, rng, args.fixed_rates)
                key = f"{pair}-{tick['timestamp'][:16]}"
                future = producer.send(TICK_TOPIC, key=key, value=tick)
                meta = future.get(timeout=10)
                logger.info(
                    "Published mock forex tick",
                    extra={
                        "topic": meta.topic,
                        "partition": meta.partition,
                        "offset": meta.offset,
                        "pair_name": pair,
                        "bid_price": tick["bid_price"],
                        "ask_price": tick["ask_price"],
                    },
                )
            if args.interval > 0:
                time.sleep(args.interval)
        producer.flush(timeout=10)
    finally:
        producer.close()


if __name__ == "__main__":
    main()
