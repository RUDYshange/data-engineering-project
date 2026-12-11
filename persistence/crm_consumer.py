import os
import signal
from collections import defaultdict

from kafka import KafkaConsumer

from persistence.db import create_connection_pool
from persistence.crm_messages import (
    parse_crm_event,
    extract_crm_record,
)
from persistence.crm_persistence import insert_crm_batch

from shared.json_logging import get_json_logger


logger = get_json_logger(__name__)


CRM_TOPICS = (
    "wtc_prod_crm.crm_system.accounts",
    "wtc_prod_crm.crm_system.addresses",
    "wtc_prod_crm.crm_system.devices",
)


def create_crm_consumer():
    """Create a Kafka consumer for the three CRM topics."""

    brokers = os.getenv(
        "KAFKA_BOOTSTRAP_SERVERS",
        "localhost:19092,localhost:29092,localhost:39092",
    )

    return KafkaConsumer(
        *CRM_TOPICS,
        bootstrap_servers=brokers.split(","),
        group_id=os.getenv(
            "CRM_CONSUMER_GROUP",
            "m3-crm-persistence",
        ),
        enable_auto_commit=False,
        auto_offset_reset=os.getenv(
            "KAFKA_AUTO_OFFSET_RESET",
            "earliest",
        ),
        consumer_timeout_ms=0,
    )


def process_messages(consumer, pool, batch_size=500):
    """
    Consume CRM events and persist them before committing offsets.

    Database inserts happen before the Kafka offset commit.
    """

    logger.info(
        "CRM persistence consumer started",
        extra={
            "event_type": "crm_consumer_started",
            "topics": list(CRM_TOPICS),
            "batch_size": batch_size,
        },
    )

    try:
        while True:

            messages = consumer.poll(
                timeout_ms=1000,
                max_records=batch_size,
            )

            if not messages:
                continue

            batches = defaultdict(list)

            for partition_messages in messages.values():

                for message in partition_messages:

                    parsed = parse_crm_event(
                        message.value
                    )

                    # Null-valued Kafka tombstone.
                    if parsed is None:
                        logger.info(
                            "CRM tombstone skipped",
                            extra={
                                "event_type": "crm_tombstone_skipped",
                                "topic": message.topic,
                                "partition": message.partition,
                                "offset": message.offset,
                            },
                        )
                        continue

                    extracted = extract_crm_record(parsed)

                    table_name = extracted["table"]

                    batches[table_name].append(
                        extracted["record"]
                    )

            # Persist every table's batch before committing.
            for table_name, records in batches.items():

                insert_crm_batch(
                    pool,
                    table_name,
                    records,
                )

            # Commit offsets only after all inserts succeed.
            consumer.commit()

            logger.info(
                "CRM consumer batch completed",
                extra={
                    "event_type": "crm_consumer_batch_completed",
                    "batch_counts": {
                        table: len(records)
                        for table, records in batches.items()
                    },
                },
            )

    except Exception:
        logger.exception(
            "CRM persistence consumer failed",
            extra={
                "event_type": "crm_consumer_failed",
            },
        )
        raise


def main():
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    pool = create_connection_pool()
    consumer = None

    try:
        consumer = create_crm_consumer()

        batch_size = int(
            os.getenv("CRM_BATCH_SIZE", "500")
        )

        process_messages(
            consumer,
            pool,
            batch_size=batch_size,
        )

    except KeyboardInterrupt:
        logger.info(
            "CRM consumer interrupted",
            extra={
                "event_type": "crm_consumer_interrupted",
            },
        )

    finally:
        if consumer is not None:
            consumer.close()

        pool.closeall()

        logger.info(
            "CRM consumer stopped",
            extra={
                "event_type": "crm_consumer_stopped",
            },
        )


if __name__ == "__main__":
    main()
