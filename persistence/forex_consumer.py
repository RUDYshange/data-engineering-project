import json
import os
import signal
import time

from threading import Event

from kafka import KafkaConsumer
from kafka.structs import OffsetAndMetadata, TopicPartition

from persistence.db import create_connection_pool

from persistence.forex_messages import (
    extract_forex_tick_record,
)

from persistence.forex_persistence import (
    insert_forex_ticks_batch,
)

from shared.json_logging import get_json_logger


logger = get_json_logger(__name__)

stop_event = Event()


def handle_shutdown(signum, frame):
    """Request a graceful shutdown."""

    logger.info("Forex persistence shutdown signal received")
    stop_event.set()


def decode_message(message):
    """Decode a Forex message from JSON into a dictionary."""

    if message.value is None:
        raise ValueError("Received an empty Forex message")

    try:
        event = json.loads(message.value.decode("utf-8"))

    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(
            "Invalid Forex JSON message"
        ) from exc

    if not isinstance(event, dict):
        raise ValueError(
            "Forex message must contain a JSON object"
        )

    return event


def flush_batch(consumer, pool, batch):
    """
    Persist the current batch and commit offsets
    only after successful database insertion.
    """

    if not batch:
        return

    pending = list(batch)

    records = [
        item["record"]
        for item in pending
    ]

    # Insert the batch into PostgreSQL.
    inserted_count = insert_forex_ticks_batch(
        pool,
        records,
    )

    # Build the offsets to commit.
    commit_offsets = {}

    for item in pending:
        partition = TopicPartition(
            item["topic"],
            item["partition"],
        )

        next_offset = item["offset"] + 1

        current = commit_offsets.get(partition)

        if current is None or next_offset > current.offset:
            commit_offsets[partition] = OffsetAndMetadata(
                next_offset,
                "",
            )

    # Commit only after the PostgreSQL insert succeeds.
    consumer.commit(offsets=commit_offsets)

    # Clear the batch after the commit succeeds.
    batch.clear()

    logger.info(
        "Forex persistence batch completed",
        extra={
            "event_type": "forex_batch_persisted",
            "attempted_count": len(records),
            "inserted_count": inserted_count,
            "duplicate_count": len(records) - inserted_count,
        },
    )


def run_consumer():
    """Consume Forex ticks and persist them in PostgreSQL."""

    global stop_event
    stop_event.clear()

    bootstrap_servers = [
        broker.strip()
        for broker in os.getenv(
            "REDPANDA_BOOTSTRAP_SERVERS",
            "localhost:19092,localhost:29092,localhost:39092",
        ).split(",")
        if broker.strip()
    ]

    topic = os.getenv("TICK_TOPIC", "tick-data")

    group_id = os.getenv(
        "FOREX_CONSUMER_GROUP",
        "m3-forex-persistence",
    )

    batch_size = int(os.getenv("BATCH_SIZE", "500"))

    flush_interval = float(
        os.getenv("PERSISTENCE_FLUSH_INTERVAL", "5")
    )

    pool = create_connection_pool()
    consumer = None

    try:
        consumer = KafkaConsumer(
            bootstrap_servers=bootstrap_servers,
            group_id=group_id,
            enable_auto_commit=False,
            auto_offset_reset="earliest",
            max_poll_records=batch_size,
        )

        consumer.subscribe([topic])

        batch = []

        last_flush = time.monotonic()

        signal.signal(signal.SIGTERM, handle_shutdown)
        signal.signal(signal.SIGINT, handle_shutdown)

        logger.info(
            "M3 Forex persistence consumer started",
            extra={
                "event_type": "consumer_started",
                "consumer_group": group_id,
                "topic": topic,
                "brokers": bootstrap_servers,
            },
        )

        while not stop_event.is_set():

            messages_by_partition = consumer.poll(
                timeout_ms=1000,
                max_records=batch_size,
            )

            for messages in messages_by_partition.values():

                for message in messages:

                    event = decode_message(message)

                    record = extract_forex_tick_record(event)

                    batch.append({
                        "record": record,
                        "topic": message.topic,
                        "partition": message.partition,
                        "offset": message.offset,
                    })

                    if len(batch) >= batch_size:

                        flush_batch(
                            consumer,
                            pool,
                            batch,
                        )

                        last_flush = time.monotonic()

            # Flush partial batches periodically.
            current_time = time.monotonic()

            if (
                batch
                and current_time - last_flush >= flush_interval
            ):

                flush_batch(
                    consumer,
                    pool,
                    batch,
                )

                last_flush = current_time

        # Persist any remaining records during shutdown.
        if batch:
            flush_batch(
                consumer,
                pool,
                batch,
            )

    except Exception:
        logger.exception(
            "Forex persistence consumer failed",
            extra={
                "event_type": "forex_consumer_failed",
                "topic": topic,
            },
        )
        raise

    finally:
        if consumer is not None:
            consumer.close()

        pool.closeall()

        logger.info(
            "M3 Forex persistence consumer stopped",
            extra={
                "event_type": "consumer_stopped",
                "topic": topic,
            },
        )


if __name__ == "__main__":
    run_consumer()
