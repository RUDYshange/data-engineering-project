from psycopg2.extras import execute_values
from shared.json_logging import get_json_logger

logger = get_json_logger(__name__)

DATA_USAGE_INSERT_SQL = """
    INSERT INTO cdr_data.data_usage_raw (
        event_id,
        source_file,
        row_number,
        msisdn,
        tower_id,
        up_bytes,
        down_bytes,
        data_type,
        ip_address,
        website_url,
        event_datetime
    )
    VALUES %s
    ON CONFLICT (event_id) DO NOTHING
    RETURNING id
    """


VOICE_CALL_INSERT_SQL = """
    INSERT INTO cdr_data.voice_calls_raw (
        event_id,
        source_file,
        row_number,
        msisdn,
        tower_id,
        call_type,
        dest_nr,
        call_duration_sec,
        start_time
    )
    VALUES %s
    ON CONFLICT (event_id) DO NOTHING
    RETURNING id
    """


def insert_data_usage_batch(pool, records):
    """Insert multiple data usage records into PostgreSQL."""

    if not records:
        return 0

    values = [
        (
            record["event_id"],
            record["source_file"],
            record["row_number"],
            record["msisdn"],
            record["tower_id"],
            record["up_bytes"],
            record["down_bytes"],
            record["data_type"],
            record["ip_address"],
            record["website_url"],
            record["event_datetime"],
        )
        for record in records
    ]

    connection = pool.getconn()

    try:
        with connection:
            with connection.cursor() as cursor:
                inserted_rows = execute_values(
                    cursor,
                    DATA_USAGE_INSERT_SQL,
                    values,
                    page_size=500,
                    fetch=True,
                )

                inserted_count = len(inserted_rows)

        logger.info(
            "CDR batch persisted",
            extra={
                "event_type": "cdr_batch_persisted",
                "target_table": "cdr_data.data_usage_raw",
                "attempted_count": len(values),
                "inserted_count": inserted_count,
            },
        )

        return inserted_count
    
    except Exception:
        logger.exception(
            "Failed to persist data usage batch",
            extra={
                "event_type": "cdr_batch_persistence_failed",
                "target_table": "cdr_data.data_usage_raw",
                "record_count": len(values),
            },
        )

        raise

    finally:
        pool.putconn(connection)


def insert_voice_calls_batch(pool, records):
    """Insert multiple voice call records into PostgreSQL."""

    if not records:
        return 0

    values = [
        (
            record["event_id"],
            record["source_file"],
            record["row_number"],
            record["msisdn"],
            record["tower_id"],
            record["call_type"],
            record["dest_nr"],
            record["call_duration_sec"],
            record["start_time"],
        )
        for record in records
    ]

    connection = pool.getconn()

    try:
        with connection:
            with connection.cursor() as cursor:
                inserted_rows = execute_values(
                    cursor,
                    VOICE_CALL_INSERT_SQL,
                    values,
                    page_size=500,
                    fetch=True,
                )

                inserted_count = len(inserted_rows)

        logger.info(
            "CDR batch persisted",
            extra={
                "event_type": "cdr_batch_persisted",
                "target_table": "cdr_data.voice_calls_raw",
                "attempted_count": len(values),
                "inserted_count": inserted_count,
            },
        )

        return inserted_count

    except Exception:
        logger.exception(
            "Failed to persist data usage batch",
            extra={
                "event_type": "cdr_batch_persistence_failed",
                "target_table": "cdr_data.voice_calls_raw",
                "record_count": len(values),
            },
        )

        raise

    finally:
        pool.putconn(connection)
