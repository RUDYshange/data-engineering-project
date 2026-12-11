from datetime import datetime


def _extract_record(event: dict, required_fields: tuple, timestamp_field: str) -> dict:
    """
    Validate a CDR event envelope and extract its nested data record.
    """

    if not isinstance(event, dict):
        raise ValueError("CDR event must be a JSON object")

    # Check the outer event metadata.
    metadata_fields = ("event_id", "source_file", "row_number", "data")

    for field in metadata_fields:
        if field not in event:
            raise ValueError(f"Missing event metadata: {field}")

    data = event["data"]

    if not isinstance(data, dict):
        raise ValueError("Event data must be a JSON object")

    # Make sure the original CDR fields are present.
    missing_fields = [
        field for field in required_fields
        if field not in data
    ]

    if missing_fields:
        raise ValueError(f"Missing CDR fields: {missing_fields}")

    # Copy only the original CDR fields.
    record = {
        "event_id": event["event_id"],
        "source_file": event["source_file"],
        "row_number": event["row_number"],
    }

    record.update({
        field: data[field]
        for field in required_fields
    })

    expected_event_id = (
        f"{event['source_file']}:{event['row_number']}"
    )

    if event["event_id"] != expected_event_id:
        raise ValueError("Event ID does not match source metadata")

    # Convert the ISO timestamp into a Python datetime object.
    try:
        record[timestamp_field] = datetime.fromisoformat(
            record[timestamp_field]
        )
    except (ValueError, TypeError) as exc:
        raise ValueError(
            f"Invalid timestamp in field: {timestamp_field}"
        ) from exc

    return record


def extract_data_usage_record(event: dict) -> dict:
    """Extract a data usage record from a Redpanda event."""

    fields = (
        "msisdn",
        "tower_id",
        "up_bytes",
        "down_bytes",
        "data_type",
        "ip_address",
        "website_url",
        "event_datetime",
    )

    return _extract_record(
        event,
        required_fields=fields,
        timestamp_field="event_datetime",
    )


def extract_voice_call_record(event: dict) -> dict:
    """Extract a voice call record from a Redpanda event."""

    fields = (
        "msisdn",
        "tower_id",
        "call_type",
        "dest_nr",
        "call_duration_sec",
        "start_time",
    )

    return _extract_record(
        event,
        required_fields=fields,
        timestamp_field="start_time",
    )
