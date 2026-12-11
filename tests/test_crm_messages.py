from datetime import datetime

from persistence.crm_messages import (
    parse_crm_event,
    extract_crm_record,
    convert_crm_timestamp,
)


def make_event(operation="c"):
    return {
        "payload": {
            "before": None,
            "after": {
                "account_id": 35744,
                "owner_name": "Josh Newton",
                "email": "jonesnaomi@example.com",
                "phone_number": "6351950794372",
                "modified_ts": 1704067217705000,
            },
            "source": {
                "ts_ms": 1796412224957,
                "schema": "crm_system",
                "table": "accounts",
            },
            "op": operation,
        }
    }


def test_tombstone_returns_none():
    assert parse_crm_event(None) is None


def test_parse_account_create_event():
    parsed = parse_crm_event(make_event("c"))

    assert parsed["operation"] == "c"
    assert parsed["source_ts_ms"] == 1796412224957
    assert parsed["source_table"] == "accounts"
    assert parsed["row_image"]["account_id"] == 35744


def test_parse_account_update_event():
    parsed = parse_crm_event(make_event("u"))

    assert parsed["operation"] == "u"
    assert parsed["row_image"]["account_id"] == 35744


def test_delete_uses_before_image():
    event = make_event("d")

    event["payload"]["before"] = {
        "account_id": 35744,
        "owner_name": "Josh Newton",
        "email": "jonesnaomi@example.com",
        "phone_number": "6351950794372",
        "modified_ts": 1704067217705000,
    }

    event["payload"]["after"] = None

    parsed = parse_crm_event(event)

    assert parsed["operation"] == "d"
    assert parsed["row_image"]["account_id"] == 35744


def test_snapshot_uses_after_image():
    parsed = parse_crm_event(make_event("r"))

    assert parsed["operation"] == "r"
    assert parsed["row_image"]["account_id"] == 35744


def test_extract_account_record():
    parsed = parse_crm_event(make_event("c"))

    extracted = extract_crm_record(parsed)

    assert extracted["table"] == "accounts"
    assert extracted["record"]["account_id"] == 35744
    assert extracted["record"]["cdc_op"] == "c"
    assert extracted["record"]["source_ts_ms"] == 1796412224957

    assert extracted["record"]["modified_ts"] == datetime(
        2024, 1, 1, 0, 0, 17, 705000
    )


def test_convert_crm_timestamp():
    result = convert_crm_timestamp(1704067217705000)

    assert result == datetime(
        2024, 1, 1, 0, 0, 17, 705000
    )