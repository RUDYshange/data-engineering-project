from datetime import datetime
from decimal import Decimal

import pytest

from persistence.forex_messages import (
    extract_forex_tick_record,
)


def test_extract_forex_tick_record():
    event = {
        "timestamp": "2024-01-01 00:00:00.500000",
        "pair_name": "MRVZAR",
        "bid_price": 2.0000,
        "ask_price": 2.0200,
        "spread": 0.0200,
    }

    record = extract_forex_tick_record(event)

    assert record["timestamp"] == datetime(
        2024, 1, 1, 0, 0, 0, 500000
    )

    assert record["pair_name"] == "MRVZAR"

    assert record["bid_price"] == Decimal("2.0")

    assert record["ask_price"] == Decimal("2.02")

    assert record["spread"] == Decimal("0.02")


def test_extract_wakmrv_tick():
    event = {
        "timestamp": "2024-01-01 00:00:01.000000",
        "pair_name": "WAKMRV",
        "bid_price": 3.0000,
        "ask_price": 3.0200,
        "spread": 0.0200,
    }

    record = extract_forex_tick_record(event)

    assert record["pair_name"] == "WAKMRV"


def test_missing_forex_field_is_rejected():
    event = {
        "timestamp": "2024-01-01 00:00:00.500000",
        "pair_name": "MRVZAR",
        "bid_price": 2.0000,
        "ask_price": 2.0200,
    }

    with pytest.raises(ValueError):
        extract_forex_tick_record(event)


def test_invalid_forex_timestamp_is_rejected():
    event = {
        "timestamp": "not-a-timestamp",
        "pair_name": "MRVZAR",
        "bid_price": 2.0000,
        "ask_price": 2.0200,
        "spread": 0.0200,
    }

    with pytest.raises(ValueError):
        extract_forex_tick_record(event)


def test_unsupported_currency_pair_is_rejected():
    event = {
        "timestamp": "2024-01-01 00:00:00.500000",
        "pair_name": "USDZAR",
        "bid_price": 2.0000,
        "ask_price": 2.0200,
        "spread": 0.0200,
    }

    with pytest.raises(ValueError):
        extract_forex_tick_record(event)


def test_invalid_bid_ask_relationship_is_rejected():
    event = {
        "timestamp": "2024-01-01 00:00:00.500000",
        "pair_name": "MRVZAR",
        "bid_price": 2.0200,
        "ask_price": 2.0000,
        "spread": 0.0200,
    }

    with pytest.raises(ValueError):
        extract_forex_tick_record(event)
