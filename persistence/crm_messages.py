import json
from datetime import datetime, timedelta


SUPPORTED_OPERATIONS = ("c", "u", "d", "r")

SUPPORTED_TABLES = (
    "accounts",
    "addresses",
    "devices",
)

EPOCH = datetime(1970, 1, 1)


def parse_crm_event(message_value):
    """
    Parse a Debezium CRM event.

    Returns None for Kafka tombstone messages.
    """

    # Kafka tombstone: the entire message value is null.
    if message_value is None:
        return None

    if isinstance(message_value, bytes):
        message_value = message_value.decode("utf-8")

    if isinstance(message_value, str):
        try:
            event = json.loads(message_value)
        except json.JSONDecodeError as exc:
            raise ValueError("Invalid CRM JSON message") from exc
    else:
        event = message_value

    if not isinstance(event, dict):
        raise ValueError("CRM event must be a JSON object")

    # Handle Kafka Connect JSONConverter envelopes.
    payload = event.get("payload", event)

    if not isinstance(payload, dict):
        raise ValueError("CRM event payload must be an object")

    operation = payload.get("op")

    if operation not in SUPPORTED_OPERATIONS:
        raise ValueError(
            f"Unsupported Debezium operation: {operation}"
        )

    source = payload.get("source")

    if not isinstance(source, dict):
        raise ValueError("CRM event is missing source metadata")

    source_table = source.get("table")
    source_schema = source.get("schema")

    if source_schema != "crm_system":
        raise ValueError(
            f"Unexpected CRM source schema: {source_schema}"
        )

    if source_table not in SUPPORTED_TABLES:
        raise ValueError(
            f"Unsupported CRM source table: {source_table}"
        )

    source_ts_ms = source.get("ts_ms")

    if source_ts_ms is None:
        raise ValueError("CRM event is missing source.ts_ms")

    if isinstance(source_ts_ms, bool) or not isinstance(
        source_ts_ms, int
    ):
        raise ValueError("source.ts_ms must be an integer")

    before = payload.get("before")
    after = payload.get("after")

    if operation == "d":
        row_image = before
    else:
        row_image = after

    if not isinstance(row_image, dict):
        raise ValueError(
            f"CRM operation {operation} has no valid row image"
        )

    return {
        "operation": operation,
        "source_ts_ms": source_ts_ms,
        "source_schema": source_schema,
        "source_table": source_table,
        "before": before,
        "after": after,
        "row_image": row_image,
    }


def convert_crm_timestamp(value):
    """
    Convert Debezium MicroTimestamp into a UTC datetime.

    Debezium MicroTimestamp is an integer containing
    microseconds since the Unix epoch.

    PostgreSQL TIMESTAMP WITHOUT TIME ZONE stores a
    timezone-naive datetime, so the result is naive UTC.
    """

    if value is None:
        raise ValueError("CRM modified_ts cannot be null")

    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("CRM modified_ts must be an integer")

    try:
        return EPOCH + timedelta(microseconds=value)
    except OverflowError as exc:
        raise ValueError("Invalid CRM modified_ts") from exc


def extract_crm_record(parsed_event):
    """
    Convert a parsed Debezium event into a database record.
    """

    table = parsed_event["source_table"]
    row = parsed_event["row_image"]

    common = {
        "cdc_op": parsed_event["operation"],
        "source_ts_ms": parsed_event["source_ts_ms"],
        "modified_ts": convert_crm_timestamp(
            row.get("modified_ts")
        ),
    }

    if table == "accounts":
        required = ("account_id",)

        fields = {
            "account_id": row.get("account_id"),
            "owner_name": row.get("owner_name"),
            "email": row.get("email"),
            "phone_number": row.get("phone_number"),
        }

    elif table == "addresses":
        required = ("account_id",)

        fields = {
            "account_id": row.get("account_id"),
            "street_address": row.get("street_address"),
            "city": row.get("city"),
            "state": row.get("state"),
            "postal_code": row.get("postal_code"),
            "country": row.get("country"),
        }

    elif table == "devices":
        required = ("device_id",)

        fields = {
            "device_id": row.get("device_id"),
            "account_id": row.get("account_id"),
            "device_name": row.get("device_name"),
            "device_type": row.get("device_type"),
            "device_os": row.get("device_os"),
        }

    else:
        raise ValueError(f"Unsupported CRM table: {table}")

    missing = [
        field for field in required
        if fields[field] is None
    ]

    if missing:
        raise ValueError(
            f"Missing CRM primary key fields: {missing}"
        )

    return {
        "table": table,
        "record": {
            **fields,
            **common,
        },
    }
