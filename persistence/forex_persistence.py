from psycopg2.extras import execute_values

from shared.json_logging import get_json_logger


logger = get_json_logger(__name__)


FOREX_TICK_INSERT_SQL = """
    INSERT INTO forex_data.forex_ticks_raw (
        timestamp,
        pair_name,
        bid_price,
        ask_price,
        spread
    )
    VALUES %s
    ON CONFLICT (pair_name, timestamp) DO NOTHING
    RETURNING id
"""


def insert_forex_ticks_batch(pool, records):
    """Insert multiple Forex ticks into PostgreSQL."""

    if not records:
        return 0

    values = [
        (
            record["timestamp"],
            record["pair_name"],
            record["bid_price"],
            record["ask_price"],
            record["spread"],
        )
        for record in records
    ]

    connection = pool.getconn()

    try:
        with connection:
            with connection.cursor() as cursor:
                inserted_rows = execute_values(
                    cursor,
                    FOREX_TICK_INSERT_SQL,
                    values,
                    page_size=500,
                    fetch=True,
                )

        inserted_count = len(inserted_rows)

        logger.info(
            "Forex tick batch persisted",
            extra={
                "event_type": "forex_batch_persisted",
                "target_table": "forex_data.forex_ticks_raw",
                "attempted_count": len(values),
                "inserted_count": inserted_count,
            },
        )

        return inserted_count

    except Exception:
        logger.exception(
            "Failed to persist Forex tick batch",
            extra={
                "event_type": "forex_batch_persistence_failed",
                "target_table": "forex_data.forex_ticks_raw",
                "record_count": len(values),
            },
        )

        raise

    finally:
        pool.putconn(connection)
