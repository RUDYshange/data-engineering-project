import json
import os
import signal
import time
from threading import Event

from kafka import KafkaConsumer
from kafka.structs import OffsetAndMetadata, TopicPartition

from persistence.db import create_connection_pool

from shared.json_logging import get_json_logger

from persistence.cdr_messages import (
    extract_data_usage_record,
    extract_voice_call_record,
)
from persistence.cdr_persistence import (
    insert_data_usage_batch,
    insert_voice_calls_batch,
)


logger = get_json_logger(__name__)

stop_event = Event()


def handle_shutdown(signum, frame):
    """Request a graceful shutdown."""
    logger.info("Shutdown signal received")
    stop_event.set()


def flush_batch(consumer, pool, batch, insert_function, description):
    """
    Persist a batch and commit its Kafka offsets only after
    the database insertion succeeds.
    """

    if not batch:
        return

    pending = list(batch)

    records = [
        item["record"]
        for item in pending
    ]

    # Insert all records in the batch into PostgreSQL.
    inserted_count = insert_function(pool, records)

    # Determine the next offset for each partition.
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

    # The database has accepted the batch.
    # Clear it before attempting the offset commit.
    batch.clear()

    # Commit only the partitions represented by this batch.
    consumer.commit(offsets=commit_offsets)

    logger.info(
        "CDR batch persisted successfully",
        extra={
            "event_type": "cdr_batch_persisted",
            "target_table": description,
            "record_count": inserted_count,
        },
    )


def decode_message(message):
    """Decode a Kafka message value from JSON into a Python dictionary."""

    if message.value is None:
        raise ValueError("Received an empty CDR message")

    event = json.loads(message.value.decode("utf-8"))

    if not isinstance(event, dict):
        raise ValueError("CDR message must contain a JSON object")

    return event


def validate_message_key(message, record):
    """Check that the Kafka message key matches the customer number."""

    if message.key is None:
        raise ValueError("CDR message does not have a Kafka key")

    key = message.key.decode("utf-8")

    if key != record["msisdn"]:
        raise ValueError(
            f"Kafka key {key} does not match "
            f"record msisdn {record['msisdn']}"
        )


def run_consumer():
    """Consume CDR events and persist them in PostgreSQL."""

    bootstrap_servers = os.getenv(
        "REDPANDA_BOOTSTRAP_SERVERS",
        "localhost:19092",
    )

    data_topic = os.getenv(
        "CDR_DATA_TOPIC",
        "cdr-data-events",
    )

    voice_topic = os.getenv(
        "CDR_VOICE_TOPIC",
        "cdr-voice-events",
    )

    group_id = os.getenv(
        "CDR_CONSUMER_GROUP",
        "m3-cdr-persistence",
    )

    batch_size = int(os.getenv("BATCH_SIZE", "500"))

    flush_interval = float(
        os.getenv("PERSISTENCE_FLUSH_INTERVAL", "5")
    )

    # Create the PostgreSQL connection pool.
    pool = create_connection_pool()

    consumer = KafkaConsumer(
        bootstrap_servers=bootstrap_servers,
        group_id=group_id,
        enable_auto_commit=False,
        auto_offset_reset="earliest",
        max_poll_records=batch_size,
    )

    consumer.subscribe([data_topic, voice_topic])

    data_usage_batch = []
    voice_calls_batch = []

    last_flush = time.monotonic()

    signal.signal(signal.SIGTERM, handle_shutdown)
    signal.signal(signal.SIGINT, handle_shutdown)

    logger.info(
        "M3 CDR persistence consumer started",
        extra={
            "event_type": "consumer_started",
            "consumer_group": group_id,
            "topics": [data_topic, voice_topic],
        },
    )

    try:
        while not stop_event.is_set():

            messages_by_partition = consumer.poll(
                timeout_ms=1000,
                max_records=batch_size,
            )

            for messages in messages_by_partition.values():

                for message in messages:

                    event = decode_message(message)

                    event_id = event.get("event_id")

                    if message.topic == data_topic:

                        record = extract_data_usage_record(event)

                        validate_message_key(message, record)

                        data_usage_batch.append({
                            "record": record,
                            "topic": message.topic,
                            "partition": message.partition,
                            "offset": message.offset,
                        })

                        logger.debug(
                            "Received data usage event: %s",
                            event_id,
                        )

                    elif message.topic == voice_topic:

                        record = extract_voice_call_record(event)

                        validate_message_key(message, record)

                        voice_calls_batch.append({
                            "record": record,
                            "topic": message.topic,
                            "partition": message.partition,
                            "offset": message.offset,
                        })

                        logger.debug(
                            "Received voice call event: %s",
                            event_id,
                        )

                    else:
                        raise ValueError(
                            f"Unexpected topic: {message.topic}"
                        )

                    # Flush a topic's batch when its threshold is reached.
                    if len(data_usage_batch) >= batch_size:

                        flush_batch(
                            consumer,
                            pool,
                            data_usage_batch,
                            insert_data_usage_batch,
                            "cdr_data.data_usage_raw",
                        )

                    if len(voice_calls_batch) >= batch_size:

                        flush_batch(
                            consumer,
                            pool,
                            voice_calls_batch,
                            insert_voice_calls_batch,
                            "cdr_data.voice_calls_raw",
                        )

            # Flush partial batches periodically.
            current_time = time.monotonic()

            if current_time - last_flush >= flush_interval:

                flush_batch(
                    consumer,
                    pool,
                    data_usage_batch,
                    insert_data_usage_batch,
                    "cdr_data.data_usage_raw",
                )

                flush_batch(
                    consumer,
                    pool,
                    voice_calls_batch,
                    insert_voice_calls_batch,
                    "cdr_data.voice_calls_raw",
                )

                last_flush = current_time

    except (ValueError, UnicodeDecodeError, TypeError):
        logger.exception(
            "Failed to decode CDR event",
            extra={
                "event_type": "cdr_message_decode_failed",
                "topic": message.topic,
                "partition": message.partition,
                "offset": message.offset,
            },
        )
        raise

    finally:
        # Flush records remaining in memory after a normal shutdown.
        # If processing failed, leave uncommitted messages for replay.
        if stop_event.is_set():
            flush_batch(
                consumer,
                pool,
                data_usage_batch,
                insert_data_usage_batch,
                "cdr_data.data_usage_raw",
            )

            flush_batch(
                consumer,
                pool,
                voice_calls_batch,
                insert_voice_calls_batch,
                "cdr_data.voice_calls_raw",
            )

        consumer.close()
        pool.closeall()

        logger.info(
            "M3 CDR persistence consumer stopped",
            extra={
                "event_type": "consumer_stopped",
            },
        )


if __name__ == "__main__":
    run_consumer()
