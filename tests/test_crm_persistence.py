import time
import uuid

from datetime import datetime

from persistence.db import create_connection_pool
from persistence.crm_persistence import insert_crm_batch


def test_crm_replay_is_idempotent():
    pool = create_connection_pool()

    # Generate unique IDs for this test.
    account_id = uuid.uuid4().int % 2_000_000_000 + 1
    device_id = uuid.uuid4().int % 2_000_000_000 + 1

    source_ts_ms = int(time.time() * 1000)

    modified_ts = datetime(2024, 1, 1, 12, 0, 0)

    test_records = {
        "accounts": [{
            "account_id": account_id,
            "owner_name": "Test Owner",
            "email": "test@example.com",
            "phone_number": "123456789",
            "modified_ts": modified_ts,
            "cdc_op": "c",
            "source_ts_ms": source_ts_ms,
        }],

        "addresses": [{
            "account_id": account_id,
            "street_address": "1 Test Street",
            "city": "Test City",
            "state": "GP",
            "postal_code": "0001",
            "country": "South Africa",
            "modified_ts": modified_ts,
            "cdc_op": "c",
            "source_ts_ms": source_ts_ms,
        }],

        "devices": [{
            "device_id": device_id,
            "account_id": account_id,
            "device_name": "Test Phone",
            "device_type": "Mobile",
            "device_os": "Android",
            "modified_ts": modified_ts,
            "cdc_op": "c",
            "source_ts_ms": source_ts_ms,
        }],
    }

    try:
        for table_name, records in test_records.items():

            # First attempt should insert one record.
            first_insert = insert_crm_batch(
                pool,
                table_name,
                records,
            )

            assert first_insert == 1

            # Replaying the same event should insert zero.
            second_insert = insert_crm_batch(
                pool,
                table_name,
                records,
            )

            assert second_insert == 0

    finally:
        # Remove only the records created by this test.
        connection = pool.getconn()

        try:
            with connection:
                with connection.cursor() as cursor:

                    cursor.execute(
                        """
                        DELETE FROM crm_data.accounts_raw
                        WHERE account_id = %s
                        AND source_ts_ms = %s
                        """,
                        (account_id, source_ts_ms),
                    )

                    cursor.execute(
                        """
                        DELETE FROM crm_data.addresses_raw
                        WHERE account_id = %s
                        AND source_ts_ms = %s
                        """,
                        (account_id, source_ts_ms),
                    )

                    cursor.execute(
                        """
                        DELETE FROM crm_data.devices_raw
                        WHERE device_id = %s
                        AND source_ts_ms = %s
                        """,
                        (device_id, source_ts_ms),
                    )

        finally:
            pool.putconn(connection)
            pool.closeall()