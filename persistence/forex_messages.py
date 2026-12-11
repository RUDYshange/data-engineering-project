from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation


SUPPORTED_PAIRS = ("MRVZAR", "WAKMRV")


def _to_decimal(value, field_name):
    """Convert a Forex price into a validated Decimal."""

    try:
        number = Decimal(str(value))

    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(
            f"Invalid numeric value for {field_name}"
        ) from exc

    if not number.is_finite():
        raise ValueError(
            f"{field_name} must be a finite number"
        )

    return number


def extract_forex_tick_record(event: dict) -> dict:
    """
    Validate and extract a Forex tick from a JSON event.
    """

    if not isinstance(event, dict):
        raise ValueError("Forex event must be a JSON object")

    required_fields = (
        "timestamp",
        "pair_name",
        "bid_price",
        "ask_price",
        "spread",
    )

    missing_fields = [
        field for field in required_fields
        if field not in event or event[field] is None
    ]

    if missing_fields:
        raise ValueError(
            f"Missing Forex fields: {missing_fields}"
        )

    # Validate the currency pair.
    pair_name = event["pair_name"]

    if not isinstance(pair_name, str):
        raise ValueError("pair_name must be a string")

    pair_name = pair_name.strip().upper()

    if pair_name not in SUPPORTED_PAIRS:
        raise ValueError(
            f"Unsupported currency pair: {pair_name}"
        )

    # Convert the timestamp.
    try:
        timestamp = datetime.fromisoformat(
            event["timestamp"]
        )

    except (ValueError, TypeError) as exc:
        raise ValueError(
            "Invalid Forex timestamp"
        ) from exc

    # The source timestamp is UTC.
    # Convert timezone-aware timestamps to UTC and remove
    # timezone information for PostgreSQL TIMESTAMP.
    if timestamp.tzinfo is not None:
        timestamp = (
            timestamp
            .astimezone(timezone.utc)
            .replace(tzinfo=None)
        )

    # Convert prices to Decimal.
    bid_price = _to_decimal(
        event["bid_price"],
        "bid_price",
    )

    ask_price = _to_decimal(
        event["ask_price"],
        "ask_price",
    )

    spread = _to_decimal(
        event["spread"],
        "spread",
    )

    # Basic price validation.
    if bid_price <= 0 or ask_price <= 0:
        raise ValueError("Forex prices must be positive")

    if ask_price < bid_price:
        raise ValueError(
            "ask_price cannot be lower than bid_price"
        )

    if spread < 0:
        raise ValueError("spread cannot be negative")

    return {
        "timestamp": timestamp,
        "pair_name": pair_name,
        "bid_price": bid_price,
        "ask_price": ask_price,
        "spread": spread,
    }
