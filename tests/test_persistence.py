import pytest
import json

from uuid import uuid4
from datetime import datetime, timedelta
from persistence.db import create_connection_pool
from persistence.cdr_consumer import decode_message
from types import SimpleNamespace

from persistence.cdr_messages import (
    extract_data_usage_record,
    extract_voice_call_record,
)
from persistence.cdr_persistence import (
    insert_data_usage_batch,
    insert_voice_calls_batch,
)

from persistence.forex_messages import (
    extract_forex_tick_record,
)

from persistence.forex_persistence import (
    insert_forex_ticks_batch,
)

@pytest.fixture(scope="module")
def pool():
    """Create a PostgreSQL connection pool for the tests."""

    connection_pool = create_connection_pool()

    yield connection_pool

    connection_pool.closeall()


def generate_test_msisdn():
    """Generate a unique 11-digit test mobile number."""
    return f"279{uuid4().int % 100000000:08d}"


def test_data_usage_event_is_persisted(pool):
    msisdn = generate_test_msisdn()

    event = {
        "event_id": "cdr_data_test.csv:2",
        "source_file": "cdr_data_test.csv",
        "row_number": 2,
        "data": {
            "msisdn": msisdn,
            "tower_id": 1386,
            "up_bytes": 356787,
            "down_bytes": 334053,
            "data_type": "audio",
            "ip_address": "41.13.189.27",
            "website_url": "https://example48.co.za/",
            "event_datetime": "2024-01-01T00:01:00.000000",
        },
    }

    try:
        # Extract the actual CSV record from the event.
        record = extract_data_usage_record(event)

        # Persist the record using the batch insertion function.
        inserted = insert_data_usage_batch(pool, [record])

        assert inserted == 1

        connection = pool.getconn()

        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        msisdn,
                        tower_id,
                        up_bytes,
                        down_bytes,
                        data_type,
                        event_datetime
                    FROM cdr_data.data_usage_raw
                    WHERE msisdn = %s
                    """,
                    (msisdn,),
                )

                row = cursor.fetchone()

            assert row is not None
            assert row[0] == msisdn
            assert row[1] == 1386
            assert row[2] == 356787
            assert row[3] == 334053
            assert row[4] == "audio"
            assert row[5] == record["event_datetime"]

        finally:
            connection.rollback()
            pool.putconn(connection)

    finally:
        # Clean up test data, including after a failed assertion.
        connection = pool.getconn()

        try:
            with connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        """
                        DELETE FROM cdr_data.data_usage_raw
                        WHERE msisdn = %s
                        """,
                        (msisdn,),
                    )
        finally:
            pool.putconn(connection)


def test_voice_call_event_is_persisted(pool):
    msisdn = generate_test_msisdn()

    event = {
        "event_id": "cdr_voice_test.csv:2",
        "source_file": "cdr_voice_test.csv",
        "row_number": 2,
        "data": {
            "msisdn": msisdn,
            "tower_id": 1812,
            "call_type": "voice",
            "dest_nr": "27836025422",
            "call_duration_sec": 678,
            "start_time": "2024-01-01T00:01:30.000000",
        },
    }

    try:
        # Extract the actual CSV record from the event.
        record = extract_voice_call_record(event)

        # Persist the record using the batch insertion function.
        inserted = insert_voice_calls_batch(pool, [record])

        assert inserted == 1

        connection = pool.getconn()

        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        msisdn,
                        tower_id,
                        call_type,
                        dest_nr,
                        call_duration_sec,
                        start_time
                    FROM cdr_data.voice_calls_raw
                    WHERE msisdn = %s
                    """,
                    (msisdn,),
                )

                row = cursor.fetchone()

            assert row is not None
            assert row[0] == msisdn
            assert row[1] == 1812
            assert row[2] == "voice"
            assert row[3] == "27836025422"
            assert row[4] == 678
            assert row[5] == record["start_time"]

        finally:
            connection.rollback()
            pool.putconn(connection)

    finally:
        # Clean up test data, including after a failed assertion.
        connection = pool.getconn()

        try:
            with connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        """
                        DELETE FROM cdr_data.voice_calls_raw
                        WHERE msisdn = %s
                        """,
                        (msisdn,),
                    )
        finally:
            pool.putconn(connection)


def test_extract_data_usage_record():
    event = {
        "event_id": "cdr_data_20240101_000000.csv:2",
        "source_file": "cdr_data_20240101_000000.csv",
        "row_number": 2,
        "data": {
            "msisdn": "27820000003",
            "tower_id": 1386,
            "up_bytes": 356787,
            "down_bytes": 334053,
            "data_type": "audio",
            "ip_address": "41.13.189.27",
            "website_url": "https://example48.co.za/",
            "event_datetime": "2024-01-01T00:01:00.000000",
        },
    }

    record = extract_data_usage_record(event)

    assert record["msisdn"] == "27820000003"
    assert record["tower_id"] == 1386
    assert record["up_bytes"] == 356787
    assert record["down_bytes"] == 334053
    assert record["data_type"] == "audio"

    assert record["event_datetime"] == datetime(
        2024, 1, 1, 0, 1, 0
    )

    assert record["event_id"] == (
        "cdr_data_20240101_000000.csv:2"
    )

    assert record["source_file"] == (
        "cdr_data_20240101_000000.csv"
    )

    assert record["row_number"] == 2


def test_extract_voice_call_record():
    event = {
        "event_id": "cdr_voice_20240101_000000.csv:2",
        "source_file": "cdr_voice_20240101_000000.csv",
        "row_number": 2,
        "data": {
            "msisdn": "27820000003",
            "tower_id": 1812,
            "call_type": "voice",
            "dest_nr": "27836025422",
            "call_duration_sec": 678,
            "start_time": "2024-01-01T00:01:30.000000",
        },
    }

    record = extract_voice_call_record(event)

    assert record["msisdn"] == "27820000003"
    assert record["tower_id"] == 1812
    assert record["call_type"] == "voice"
    assert record["dest_nr"] == "27836025422"
    assert record["call_duration_sec"] == 678

    assert record["start_time"] == datetime(
        2024, 1, 1, 0, 1, 30
    )

    assert record["event_id"] == (
        "cdr_voice_20240101_000000.csv:2"
    )

    assert record["source_file"] == (
        "cdr_voice_20240101_000000.csv"
    )

    assert record["row_number"] == 2


def test_missing_data_section_is_rejected():
    event = {
        "event_id": "cdr_data_test.csv:2",
        "source_file": "cdr_data_test.csv",
        "row_number": 2,
    }

    with pytest.raises(ValueError):
        extract_data_usage_record(event)


def test_invalid_event_timestamp_is_rejected():
    event = {
        "event_id": "cdr_data_test.csv:2",
        "source_file": "cdr_data_test.csv",
        "row_number": 2,
        "data": {
            "msisdn": "27820000003",
            "tower_id": 1386,
            "up_bytes": 356787,
            "down_bytes": 334053,
            "data_type": "audio",
            "ip_address": "41.13.189.27",
            "website_url": "https://example48.co.za/",
            "event_datetime": "not-a-timestamp",
        },
    }

    with pytest.raises(ValueError):
        extract_data_usage_record(event)   

    
def test_decode_json_message():
    payload = {
        "event_id": "cdr_data_test.csv:2",
        "source_file": "cdr_data_test.csv",
        "row_number": 2,
        "data": {
            "msisdn": "27820000003",
        },
    }

    message = SimpleNamespace(
        value=json.dumps(payload).encode("utf-8")
    )

    result = decode_message(message)

    assert result["event_id"] == "cdr_data_test.csv:2"
    assert result["data"]["msisdn"] == "27820000003"



def get_event_row_count(pool, table_name, event_id):
    """
    Return the number of database rows matching an event ID.

    table_name must be one of the fixed table names used
    in these tests.
    """

    connection = pool.getconn()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT COUNT(*)
                FROM {table_name}
                WHERE event_id = %s
                """,
                (event_id,),
            )

            return cursor.fetchone()[0]

    finally:
        connection.rollback()
        pool.putconn(connection)


def delete_test_event(pool, table_name, event_id):
    """Delete a test record after the test finishes."""

    connection = pool.getconn()

    try:
        with connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"""
                    DELETE FROM {table_name}
                    WHERE event_id = %s
                    """,
                    (event_id,),
                )

    finally:
        pool.putconn(connection)


def test_replaying_data_usage_event_does_not_duplicate(pool):
    msisdn = generate_test_msisdn()

    source_file = f"cdr_replay_{uuid4().hex}.csv"
    row_number = 2

    event_id = f"{source_file}:{row_number}"

    event = {
        "event_id": event_id,
        "source_file": source_file,
        "row_number": row_number,
        "data": {
            "msisdn": msisdn,
            "tower_id": 1386,
            "up_bytes": 356787,
            "down_bytes": 334053,
            "data_type": "audio",
            "ip_address": "41.13.189.27",
            "website_url": "https://example48.co.za/",
            "event_datetime": "2024-01-01T00:01:00.000000",
        },
    }

    try:
        record = extract_data_usage_record(event)

        # Verify that event metadata was preserved.
        assert record["event_id"] == event_id
        assert record["source_file"] == source_file
        assert record["row_number"] == row_number

        # First insertion.
        first_inserted = insert_data_usage_batch(
            pool,
            [record],
        )

        # Replay the exact same event.
        second_inserted = insert_data_usage_batch(
            pool,
            [record],
        )

        # First insertion succeeds; replay inserts nothing.
        assert first_inserted == 1
        assert second_inserted == 0

        # Verify the actual PostgreSQL row count.
        row_count = get_event_row_count(
            pool,
            "cdr_data.data_usage_raw",
            event_id,
        )

        assert row_count == 1

    finally:
        # Remove the test record, including after a failed assertion.
        delete_test_event(
            pool,
            "cdr_data.data_usage_raw",
            event_id,
        )


def test_replaying_voice_call_event_does_not_duplicate(pool):
    msisdn = generate_test_msisdn()

    source_file = f"cdr_voice_replay_{uuid4().hex}.csv"
    row_number = 2

    event_id = f"{source_file}:{row_number}"

    event = {
        "event_id": event_id,
        "source_file": source_file,
        "row_number": row_number,
        "data": {
            "msisdn": msisdn,
            "tower_id": 1812,
            "call_type": "voice",
            "dest_nr": "27836025422",
            "call_duration_sec": 678,
            "start_time": "2024-01-01T00:01:30.000000",
        },
    }

    try:
        record = extract_voice_call_record(event)

        # Verify that event metadata was preserved.
        assert record["event_id"] == event_id
        assert record["source_file"] == source_file
        assert record["row_number"] == row_number

        # First insertion.
        first_inserted = insert_voice_calls_batch(
            pool,
            [record],
        )

        # Replay the exact same event.
        second_inserted = insert_voice_calls_batch(
            pool,
            [record],
        )

        # First insertion succeeds; replay inserts nothing.
        assert first_inserted == 1
        assert second_inserted == 0

        # Verify the actual PostgreSQL row count.
        row_count = get_event_row_count(
            pool,
            "cdr_data.voice_calls_raw",
            event_id,
        )

        assert row_count == 1

    finally:
        # Remove the test record, including after a failed assertion.
        delete_test_event(
            pool,
            "cdr_data.voice_calls_raw",
            event_id,
        )



def test_replaying_forex_tick_does_not_duplicate(pool):
    pair_name = "MRVZAR"

    # Generate a unique timestamp for this test.
    tick_datetime = (
        datetime(2024, 1, 1)
        + timedelta(
            microseconds=uuid4().int % 86400000000
        )
    )

    timestamp = tick_datetime.strftime(
        "%Y-%m-%d %H:%M:%S.%f"
    )

    event = {
        "timestamp": timestamp,
        "pair_name": pair_name,
        "bid_price": 2.0000,
        "ask_price": 2.0200,
        "spread": 0.0200,
    }

    try:
        record = extract_forex_tick_record(event)

        # First insertion.
        first_inserted = insert_forex_ticks_batch(
            pool,
            [record],
        )

        # Replay the exact same Forex tick.
        second_inserted = insert_forex_ticks_batch(
            pool,
            [record],
        )

        assert first_inserted == 1
        assert second_inserted == 0

        # Verify the actual number of rows in PostgreSQL.
        connection = pool.getconn()

        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT COUNT(*)
                    FROM forex_data.forex_ticks_raw
                    WHERE pair_name = %s
                    AND timestamp = %s
                    """,
                    (pair_name, record["timestamp"]),
                )

                row_count = cursor.fetchone()[0]

            assert row_count == 1

        finally:
            connection.rollback()
            pool.putconn(connection)

    finally:
        # Clean up the test record.
        connection = pool.getconn()

        try:
            with connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        """
                        DELETE FROM forex_data.forex_ticks_raw
                        WHERE pair_name = %s
                        AND timestamp = %s
                        """,
                        (pair_name, tick_datetime),
                    )

        finally:
            pool.putconn(connection)
