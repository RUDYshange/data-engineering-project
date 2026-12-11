from psycopg2.extras import execute_values

from shared.json_logging import get_json_logger


logger = get_json_logger(__name__)


CRM_INSERT_SQL = {
    "accounts": """
        INSERT INTO crm_data.accounts_raw (
            account_id,
            owner_name,
            email,
            phone_number,
            modified_ts,
            cdc_op,
            source_ts_ms
        )
        VALUES %s
        ON CONFLICT (account_id, source_ts_ms) DO NOTHING
        RETURNING raw_id
    """,

    "addresses": """
        INSERT INTO crm_data.addresses_raw (
            account_id,
            street_address,
            city,
            state,
            postal_code,
            country,
            modified_ts,
            cdc_op,
            source_ts_ms
        )
        VALUES %s
        ON CONFLICT (account_id, source_ts_ms) DO NOTHING
        RETURNING raw_id
    """,

    "devices": """
        INSERT INTO crm_data.devices_raw (
            device_id,
            account_id,
            device_name,
            device_type,
            device_os,
            modified_ts,
            cdc_op,
            source_ts_ms
        )
        VALUES %s
        ON CONFLICT (device_id, source_ts_ms) DO NOTHING
        RETURNING raw_id
    """,
}


CRM_COLUMNS = {
    "accounts": (
        "account_id",
        "owner_name",
        "email",
        "phone_number",
        "modified_ts",
        "cdc_op",
        "source_ts_ms",
    ),

    "addresses": (
        "account_id",
        "street_address",
        "city",
        "state",
        "postal_code",
        "country",
        "modified_ts",
        "cdc_op",
        "source_ts_ms",
    ),

    "devices": (
        "device_id",
        "account_id",
        "device_name",
        "device_type",
        "device_os",
        "modified_ts",
        "cdc_op",
        "source_ts_ms",
    ),
}


def insert_crm_batch(pool, table_name, records):
    """
    Insert a batch of CRM CDC records.

    Duplicate events are ignored using the table's
    composite unique constraint.
    """

    if not records:
        return 0

    if table_name not in CRM_INSERT_SQL:
        raise ValueError(
            f"Unsupported CRM target table: {table_name}"
        )

    columns = CRM_COLUMNS[table_name]

    values = [
        tuple(record[column] for column in columns)
        for record in records
    ]

    connection = pool.getconn()

    target_table = f"crm_data.{table_name}_raw"

    try:
        with connection:
            with connection.cursor() as cursor:
                inserted_rows = execute_values(
                    cursor,
                    CRM_INSERT_SQL[table_name],
                    values,
                    page_size=500,
                    fetch=True,
                )

        inserted_count = len(inserted_rows)

        logger.info(
            "CRM batch persisted",
            extra={
                "event_type": "crm_batch_persisted",
                "target_table": target_table,
                "attempted_count": len(values),
                "inserted_count": inserted_count,
            },
        )

        return inserted_count

    except Exception:
        logger.exception(
            "Failed to persist CRM batch",
            extra={
                "event_type": "crm_batch_persistence_failed",
                "target_table": target_table,
                "record_count": len(values),
            },
        )

        raise

    finally:
        pool.putconn(connection)
