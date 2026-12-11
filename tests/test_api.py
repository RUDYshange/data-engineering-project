
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from api.database import (
    get_usage_repository,
    ScyllaUnavailableError,
)
from api.main import app
from api.schema import (
    parse_api_timestamp,
    format_api_timestamp,
    UsageRequest,
    UsageResponse,
)


client = TestClient(app)


# --------------------------------------------------
# Fake ScyllaDB repository
# --------------------------------------------------

class FakeUsageRepository:

    def __init__(self):
        self.rows = []
        self.error = None
        self.last_query = None

    def fetch_usage(
        self,
        msisdn,
        start_time,
        end_time,
    ):
        self.last_query = (
            msisdn,
            start_time,
            end_time,
        )

        if self.error:
            raise self.error

        return self.rows


# --------------------------------------------------
# Pytest fixtures
# --------------------------------------------------

@pytest.fixture
def fake_repository(monkeypatch):
    repository = FakeUsageRepository()

    monkeypatch.setitem(
        app.dependency_overrides,
        get_usage_repository,
        lambda: repository,
    )

    return repository


@pytest.fixture
def api_credentials(monkeypatch):
    username = "capstone_user"
    password = "correct_password"

    monkeypatch.setenv("API_USERNAME", username)
    monkeypatch.setenv("API_PASSWORD", password)

    return username, password


# --------------------------------------------------
# Day 8: ScyllaDB API tests
# --------------------------------------------------

def test_data_usage_returns_records(
    fake_repository,
    api_credentials,
):
    fake_repository.rows = [
        SimpleNamespace(
            category="data",
            usage_type="video",
            total=7.0,
            measure="WAK",
            start_time=datetime(
                2024, 1, 1, 0, 0, 0,
                tzinfo=timezone.utc,
            ),
        )
    ]

    response = client.get(
        "/data_usage",
        params={
            "msisdn": "2712345678",
            "start_time": "20240101000000",
            "end_time": "20240101235959",
        },
        auth=api_credentials,
    )

    assert response.status_code == 200

    assert response.json()["usage"][0] == {
        "category": "data",
        "usage_type": "video",
        "total": 7.0,
        "measure": "WAK",
        "start_time": "2024-01-01 00:00:00",
    }

    # Confirm that the API queried the correct subscriber
    # and time range.
    assert fake_repository.last_query == (
        "2712345678",
        datetime(
            2024, 1, 1, 0, 0, 0,
            tzinfo=timezone.utc,
        ),
        datetime(
            2024, 1, 1, 23, 59, 59,
            tzinfo=timezone.utc,
        ),
    )

    # Confirm that the response satisfies the API contract.
    validated_response = UsageResponse.model_validate(
        response.json()
    )

    assert validated_response.msisdn == "2712345678"


def test_data_usage_returns_404(
    fake_repository,
    api_credentials,
):
    fake_repository.rows = []

    response = client.get(
        "/data_usage",
        params={
            "msisdn": "2712345678",
            "start_time": "20240101000000",
            "end_time": "20240101235959",
        },
        auth=api_credentials,
    )

    assert response.status_code == 404


def test_data_usage_returns_503(
    fake_repository,
    api_credentials,
):
    fake_repository.error = ScyllaUnavailableError(
        "ScyllaDB unavailable"
    )

    response = client.get(
        "/data_usage",
        params={
            "msisdn": "2712345678",
            "start_time": "20240101000000",
            "end_time": "20240101235959",
        },
        auth=api_credentials,
    )

    assert response.status_code == 503


# --------------------------------------------------
# Day 5: Authentication tests
# --------------------------------------------------

def test_missing_credentials_return_401(monkeypatch):
    monkeypatch.delenv("API_USERNAME", raising=False)
    monkeypatch.delenv("API_PASSWORD", raising=False)

    response = client.get("/health")

    assert response.status_code == 401
    assert "www-authenticate" in response.headers


def test_wrong_username_returns_401(api_credentials):
    response = client.get(
        "/health",
        auth=("wrong_user", api_credentials[1]),
    )

    assert response.status_code == 401


def test_wrong_password_returns_401(api_credentials):
    response = client.get(
        "/health",
        auth=(api_credentials[0], "wrong_password"),
    )

    assert response.status_code == 401


def test_correct_credentials_return_200(api_credentials):
    response = client.get(
        "/health",
        auth=api_credentials,
    )

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


# --------------------------------------------------
# Day 5: Timestamp tests
# --------------------------------------------------

def test_timestamp_round_trip():
    original = "20240101010203"

    parsed = parse_api_timestamp(original)
    converted_back = format_api_timestamp(parsed)

    assert converted_back == original


def test_valid_request_is_accepted():
    request = UsageRequest(
        msisdn="0900832094334",
        start_time="20240101000000",
        end_time="20240101235959",
    )

    assert request.msisdn == "0900832094334"


def test_invalid_request_timestamp_is_rejected():
    with pytest.raises(ValidationError):
        UsageRequest(
            msisdn="0900832094334",
            start_time="20240230000000",
            end_time="20240301235959",
        )


def test_request_start_time_after_end_time_is_rejected():
    with pytest.raises(ValidationError):
        UsageRequest(
            msisdn="0900832094334",
            start_time="20240102000000",
            end_time="20240101000000",
        )

def test_data_usage_rejects_invalid_timestamp_returns_400(
    fake_repository,
    api_credentials,
):
    response = client.get(
        "/data_usage",
        params={
            "msisdn": "2712345678",
            "start_time": "20240230000000",
            "end_time": "20240301235959",
        },
        auth=api_credentials,
    )

    assert response.status_code == 400

    # Invalid input must be rejected before querying ScyllaDB.
    assert fake_repository.last_query is None


# --------------------------------------------------
# API schema validation tests
# --------------------------------------------------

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
                "start_time": "2024-01-01 10:30:00",
            }
        ],
    }


def test_unexpected_response_field_is_rejected():
    payload = valid_response()

    payload["unexpected_field"] = "not part of the contract"

    with pytest.raises(ValidationError):
        UsageResponse.model_validate(payload)


def test_unexpected_usage_field_is_rejected():
    payload = valid_response()

    payload["usage"][0]["unexpected_field"] = "not allowed"

    with pytest.raises(ValidationError):
        UsageResponse.model_validate(payload)


# --------------------------------------------------
# API endpoint authentication
# --------------------------------------------------

def test_data_usage_rejects_wrong_credentials(
    api_credentials,
):
    response = client.get(
        "/data_usage",
        params={
            "msisdn": "2712345678",
            "start_time": "20240101010203",
            "end_time": "20240101010203",
        },
        auth=("wrong_user", "wrong_password"),
    )

    assert response.status_code == 401

# --------------------------------------------------
# MSISDNS Validation Tests
# --------------------------------------------------

@pytest.mark.parametrize(
    "msisdn",
    [
        "2712345678",
        "27820000001",
        "0900832094334",
    ],
)
def test_valid_msisdn_is_accepted(msisdn):

    request = UsageRequest(
        msisdn=msisdn,
        start_time="20240101000000",
        end_time="20240101235959",
    )

    assert request.msisdn == msisdn

@pytest.mark.parametrize(
    "msisdn",
    [
        "",
        "123",
        "271234567A",
        "271234-5678",
        "+2712345678",
        "271234 5678",
        "1234567890123456",
    ],
)
def test_invalid_msisdn_is_rejected(msisdn):

    with pytest.raises(ValidationError):
        UsageRequest(
            msisdn=msisdn,
            start_time="20240101000000",
            end_time="20240101235959",
        )

@pytest.mark.parametrize(
    "timestamp",
    [
        "2024010100000",
        "202401010000000",
        "2024010100000A",
        "2024-01-01",
        "",
    ],
)
def test_invalid_timestamp_format_is_rejected(timestamp):

    with pytest.raises(ValidationError):
        UsageRequest(
            msisdn="2712345678",
            start_time=timestamp,
            end_time="20240101235959",
        )

@pytest.mark.parametrize(
    "timestamp",
    [
        "20240230000000",
        "20241301000000",
        "20240101246000",
        "20240101235960",
    ],
)
def test_invalid_calendar_timestamp_is_rejected(timestamp):

    with pytest.raises(ValidationError):
        UsageRequest(
            msisdn="2712345678",
            start_time=timestamp,
            end_time="20240131235959",
        )

@pytest.mark.parametrize(
    ("invalid_params", "expected_parameter"),
    [
        (
            {"msisdn": "INVALID"},
            "msisdn",
        ),
        (
            {"start_time": "2024010100000"},
            "start_time",
        ),
        (
            {"start_time": "20240230000000"},
            "start_time",
        ),
        (
            {"end_time": "20241301000000"},
            "end_time",
        ),
        (
            {
                "start_time": "20240102000000",
                "end_time": "20240101000000",
            },
            "start_time",
        ),
    ],
)
def test_invalid_api_parameters_return_400(
    invalid_params,
    expected_parameter,
    fake_repository,
    api_credentials,
):
    params = {
        "msisdn": "2712345678",
        "start_time": "20240101000000",
        "end_time": "20240101235959",
    }

    params.update(invalid_params)

    response = client.get(
        "/data_usage",
        params=params,
        auth=api_credentials,
    )

    assert response.status_code == 400

    assert expected_parameter in str(
        response.json()["detail"]
    )

    # Invalid requests must not query ScyllaDB.
    assert fake_repository.last_query is None


@pytest.mark.parametrize(
    "missing_parameter",
    ["msisdn", "start_time", "end_time"],
)
def test_missing_api_parameter_returns_400(
    missing_parameter,
    fake_repository,
    api_credentials,
):
    params = {
        "msisdn": "2712345678",
        "start_time": "20240101000000",
        "end_time": "20240101235959",
    }

    params.pop(missing_parameter)

    response = client.get(
        "/data_usage",
        params=params,
        auth=api_credentials,
    )

    assert response.status_code == 400

    assert missing_parameter in str(
        response.json()["detail"]
    )

    assert fake_repository.last_query is None