
import json
import os
import secrets
import time
from datetime import datetime, timezone
from uuid import uuid4

import psycopg2
import pytest
from confluent_kafka import Consumer

ACCOUNTS_TOPIC = "wtc_prod_crm.crm_system.accounts"
ADDRESSES_TOPIC = "wtc_prod_crm.crm_system.addresses"

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_CDC_INTEGRATION") != "1",
    reason="Set RUN_CDC_INTEGRATION=1 to run live CDC tests",
)


def unwrap_event(value: bytes) -> dict:
    """Decode a Debezium event, including Kafka Connect JSON envelopes."""
    event = json.loads(value.decode("utf-8"))

    if isinstance(event, dict) and isinstance(event.get("payload"), dict):
        return event["payload"]

    return event


def wait_for_events(
    consumer: Consumer,
    account_id: int,
    timeout_seconds: int = 45,
) -> set:
    """Wait for matching INSERT events on both CRM topics."""
    pending_topics = {ACCOUNTS_TOPIC, ADDRESSES_TOPIC}
    deadline = time.monotonic() + timeout_seconds

    while pending_topics and time.monotonic() < deadline:
        message = consumer.poll(1.0)

        if message is None:
            continue

        if message.error():
            pytest.fail(f"Kafka consumer error: {message.error()}")

        if message.value() is None:
            continue

        if message.topic() not in pending_topics:
            continue

        event = unwrap_event(message.value())
        after = event.get("after") or {}

        if (
            event.get("op") == "c"
            and after.get("account_id") == account_id
        ):
            pending_topics.remove(message.topic())

    return pending_topics


def test_accounts_and_addresses_changes_reach_redpanda():
    """Verify INSERT events for accounts and addresses."""
    db_password = os.getenv("CDC_TEST_DB_PASSWORD")
    db_user = os.getenv("CDC_TEST_DB_USER")

    if not db_password or not db_user:
        pytest.fail(
            "Set CDC_TEST_DB_USER and CDC_TEST_DB_PASSWORD in .env"
        )

    bootstrap_servers = os.getenv(
        "CDC_TEST_BOOTSTRAP_SERVERS",
        "localhost:19092",
    )

    database = {
        "host": os.getenv("CDC_TEST_DB_HOST", "localhost"),
        "port": int(os.getenv("CDC_TEST_DB_PORT", "15432")),
        "dbname": os.getenv("CDC_TEST_DB_NAME", "wtc_prod"),
        "user": db_user,
        "password": db_password,
    }

    account_id = secrets.randbelow(1_000_000_000) + 1
    modified_ts = datetime.now(timezone.utc).replace(tzinfo=None)

    consumer = Consumer({
        "bootstrap.servers": bootstrap_servers,
        "group.id": f"cdc-integration-{uuid4()}",
        "auto.offset.reset": "latest",
        "enable.auto.commit": False,
    })

    connection = None
    records_created = False

    try:
        consumer.subscribe([ACCOUNTS_TOPIC, ADDRESSES_TOPIC])

        # Wait until both topics have consumer assignments.
        deadline = time.monotonic() + 20

        while time.monotonic() < deadline:
            consumer.poll(0.25)

            assigned_topics = {
                partition.topic
                for partition in consumer.assignment()
            }

            if {
                ACCOUNTS_TOPIC,
                ADDRESSES_TOPIC,
            }.issubset(assigned_topics):
                break

        assert {
            ACCOUNTS_TOPIC,
            ADDRESSES_TOPIC,
        }.issubset({
            partition.topic
            for partition in consumer.assignment()
        }), "Consumer could not subscribe to both CDC topics"

        connection = psycopg2.connect(**database)

        with connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO crm_system.accounts
                    (account_id, owner_name, email, phone_number, modified_ts)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (
                        account_id,
                        "CDC Integration Test",
                        f"cdc-{account_id}@example.com",
                        "0000000000",
                        modified_ts,
                    ),
                )

                cursor.execute(
                    """
                    INSERT INTO crm_system.addresses
                    (account_id, street_address, city, state,
                     postal_code, country, modified_ts)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        account_id,
                        "CDC Test Street",
                        "Johannesburg",
                        "Gauteng",
                        "2000",
                        "South Africa",
                        modified_ts,
                    ),
                )

        records_created = True

        missing_topics = wait_for_events(
            consumer,
            account_id,
        )

        assert not missing_topics, (
            f"No matching INSERT events received on: "
            f"{sorted(missing_topics)}"
        )

    finally:
        if records_created and connection is not None:
            with connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "DELETE FROM crm_system.addresses "
                        "WHERE account_id = %s",
                        (account_id,),
                    )
                    cursor.execute(
                        "DELETE FROM crm_system.accounts "
                        "WHERE account_id = %s",
                        (account_id,),
                    )

        if connection is not None:
            connection.close()

        consumer.close()
