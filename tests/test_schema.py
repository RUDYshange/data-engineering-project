import pytest
from pydantic import ValidationError

from api.schema import UsageItem, UsageResponse


def valid_response():
    """Return a valid example API response."""
    return {
        "msisdn": "0900832094334",
        "start_time": "20240101000000",
        "end_time": "20240101235959",
        "usage": [
            {
                "category": "data",
                "usage_type": "audio",
                "total": 1048576,
                "measure": "bytes",
                "start_time": "2024-01-01 10:30:00"
            }
        ]
    }


# ----------------------------------------
# Valid response tests
# ----------------------------------------

def test_valid_data_response():
    response = UsageResponse.model_validate(valid_response())

    assert response.msisdn == "0900832094334"
    assert response.start_time == "20240101000000"
    assert response.end_time == "20240101235959"
    assert response.usage[0].category == "data"
    assert response.usage[0].total == 1048576


def test_valid_call_usage():
    payload = valid_response()

    payload["usage"][0] = {
        "category": "call",
        "usage_type": "voice",
        "total": 120,
        "measure": "seconds",
        "start_time": "2024-01-01 11:00:00"
    }

    response = UsageResponse.model_validate(payload)

    assert response.usage[0].category == "call"
    assert response.usage[0].measure == "seconds"


# ----------------------------------------
# Required field tests
# ----------------------------------------

def test_missing_msisdn_is_rejected():
    payload = valid_response()
    del payload["msisdn"]

    with pytest.raises(ValidationError):
        UsageResponse.model_validate(payload)


# ----------------------------------------
# Outer timestamp tests
# ----------------------------------------

@pytest.mark.parametrize(
    "timestamp",
    [
        "2024010100000",      # Too short
        "202401010000000",    # Too long
        "2024-01-01 00:00:00",  # Wrong format
        "20240230000000",     # Invalid calendar date
    ]
)
def test_invalid_outer_timestamp_is_rejected(timestamp):
    payload = valid_response()
    payload["start_time"] = timestamp

    with pytest.raises(ValidationError):
        UsageResponse.model_validate(payload)


# ----------------------------------------
# Inner timestamp tests
# ----------------------------------------

@pytest.mark.parametrize(
    "timestamp",
    [
        "2024-01-01",            # Missing time
        "01-01-2024 10:30:00",   # Wrong format
        "2024-02-30 10:30:00",   # Invalid date
    ]
)
def test_invalid_usage_timestamp_is_rejected(timestamp):
    payload = valid_response()
    payload["usage"][0]["start_time"] = timestamp

    with pytest.raises(ValidationError):
        UsageResponse.model_validate(payload)


# ----------------------------------------
# Usage item validation tests
# ----------------------------------------

def test_negative_usage_total_is_rejected():
    payload = valid_response()
    payload["usage"][0]["total"] = -100

    with pytest.raises(ValidationError):
        UsageResponse.model_validate(payload)


def test_unknown_category_is_rejected():
    payload = valid_response()
    payload["usage"][0]["category"] = "sms"

    with pytest.raises(ValidationError):
        UsageResponse.model_validate(payload)


def test_unknown_measure_is_rejected():
    payload = valid_response()
    payload["usage"][0]["measure"] = "minutes"

    with pytest.raises(ValidationError):
        UsageResponse.model_validate(payload)


def test_empty_usage_list_is_rejected():
    payload = valid_response()
    payload["usage"] = []

    with pytest.raises(ValidationError):
        UsageResponse.model_validate(payload)


# ----------------------------------------
# Request time range tests
# ----------------------------------------

def test_start_time_after_end_time_is_rejected():
    payload = valid_response()

    payload["start_time"] = "20240102000000"
    payload["end_time"] = "20240101000000"

    with pytest.raises(ValidationError):
        UsageResponse.model_validate(payload)
