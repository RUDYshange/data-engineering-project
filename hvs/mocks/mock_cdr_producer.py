"""Deterministic mock CDR producer (data + voice) for pre-Gate-1 dev."""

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
DATA_TOPIC = os.getenv("CDR_DATA_TOPIC", "cdr-data-events")
VOICE_TOPIC = os.getenv("CDR_VOICE_TOPIC", "cdr-voice-events")

TEST_MSISDNS = [
    "27820000001",  # Golden test subscriber (includes exact 1 GiB vector)
    "27820000002",
    "27820000003",
    "27820000004",
    "27820000005",
]
DATA_TYPES = ["video", "audio", "image", "text", "application"]
CALL_TYPES = ["voice", "video"]
GIB_BYTES = 1024**3  # 1,073,741,824 bytes (Decision #17)


def _utc_micro_iso(dt: datetime) -> str:
    """Format timestamp as naive UTC ISO-8601 with microseconds (M1 match)."""
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt.isoformat(timespec="microseconds")


def build_producer(brokers: list[str]) -> KafkaProducer:
    return KafkaProducer(
        bootstrap_servers=brokers,
        key_serializer=lambda k: k.encode("utf-8"),
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
        acks="all",
        linger_ms=int(os.getenv("KAFKA_LINGER_MS", "20")),
    )


def generate_mock_data_events(
    count: int,
    base_time: datetime,
    seed: int,
    source_file: str,
) -> list[dict]:
    rng = random.Random(seed)
    events: list[dict] = []

    for row_num in range(1, count + 1):
        event_dt = base_time + timedelta(seconds=row_num * 30)
        if row_num == 1:
            # Deterministic 1 GiB test vector on TEST_MSISDNS[0]
            msisdn = TEST_MSISDNS[0]
            up_bytes = GIB_BYTES // 2
            down_bytes = GIB_BYTES - up_bytes
            data_type = "video"
        else:
            msisdn = rng.choice(TEST_MSISDNS)
            up_bytes = rng.randint(100_000, 1_000_000)
            down_bytes = rng.randint(100_000, 1_000_000)
            data_type = rng.choice(DATA_TYPES)

        ip_octets = f"{rng.randint(1, 254)}.{rng.randint(1, 254)}"
        events.append(
            {
                "event_id": f"{source_file}:{row_num}",
                "source_file": source_file,
                "row_number": row_num,
                "data": {
                    "msisdn": msisdn,
                    "tower_id": rng.randint(1, 2000),
                    "up_bytes": up_bytes,
                    "down_bytes": down_bytes,
                    "data_type": data_type,
                    "ip_address": f"41.13.{ip_octets}",
                    "website_url": (
                        f"https://example{rng.randint(1, 50)}.co.za/"
                    ),
                    "event_datetime": _utc_micro_iso(event_dt),
                },
            }
        )
    return events


def generate_mock_voice_events(
    count: int,
    base_time: datetime,
    seed: int,
    source_file: str,
) -> list[dict]:
    rng = random.Random(seed + 1000)
    events: list[dict] = []

    for row_num in range(1, count + 1):
        start_dt = base_time + timedelta(seconds=row_num * 45)
        if row_num == 1:
            # Deterministic 60-second voice call vector on TEST_MSISDNS[0]
            msisdn = TEST_MSISDNS[0]
            call_type = "voice"
            call_duration_sec = 60
        else:
            msisdn = rng.choice(TEST_MSISDNS)
            call_type = rng.choice(CALL_TYPES)
            call_duration_sec = rng.randint(1, 1800)

        events.append(
            {
                "event_id": f"{source_file}:{row_num}",
                "source_file": source_file,
                "row_number": row_num,
                "data": {
                    "msisdn": msisdn,
                    "tower_id": rng.randint(1, 2000),
                    "call_type": call_type,
                    "dest_nr": f"2783{rng.randint(1000000, 9999999)}",
                    "call_duration_sec": call_duration_sec,
                    "start_time": _utc_micro_iso(start_dt),
                },
            }
        )
    return events


def publish_events(
    producer: KafkaProducer,
    topic: str,
    events: list[dict],
    interval_sec: float,
) -> None:
    for event in events:
        msisdn = event["data"]["msisdn"]
        future = producer.send(topic, key=msisdn, value=event)
        meta = future.get(timeout=10)
        logger.info(
            "Published mock CDR event",
            extra={
                "topic": meta.topic,
                "partition": meta.partition,
                "offset": meta.offset,
                "event_id": event["event_id"],
                "msisdn": msisdn,
            },
        )
        if interval_sec > 0:
            time.sleep(interval_sec)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Mock CDR event producer for Redpanda."
    )
    parser.add_argument(
        "--count", type=int, default=10, help="Events per CDR topic."
    )
    parser.add_argument(
        "--seed", type=int, default=42, help="Deterministic RNG seed."
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=0.0,
        help="Delay (s) between messages.",
    )
    parser.add_argument(
        "--replay",
        action="store_true",
        help="Publish batch twice to test replay dedup.",
    )
    args = parser.parse_args()

    brokers = [
        b.strip()
        for b in os.getenv("REDPANDA_BROKERS", DEFAULT_BROKERS).split(",")
        if b.strip()
    ]
    base_time = datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    data_file = "cdr_data_20240101_000000.csv"
    voice_file = "cdr_voice_20240101_000000.csv"

    data_events = generate_mock_data_events(
        args.count, base_time, args.seed, data_file
    )
    voice_events = generate_mock_voice_events(
        args.count, base_time, args.seed, voice_file
    )

    producer = build_producer(brokers)
    try:
        runs = 2 if args.replay else 1
        for run_idx in range(1, runs + 1):
            logger.info(
                "Starting mock CDR publish run",
                extra={"run": run_idx, "count": args.count},
            )
            publish_events(producer, DATA_TOPIC, data_events, args.interval)
            publish_events(producer, VOICE_TOPIC, voice_events, args.interval)
        producer.flush(timeout=10)
    finally:
        producer.close()


if __name__ == "__main__":
    main()
