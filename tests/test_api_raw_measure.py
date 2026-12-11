from datetime import datetime, timezone
from types import SimpleNamespace

from fastapi.testclient import TestClient

from api.database import get_usage_repository
from api.main import app, authenticate_user

URL = (
    "/data_usage?msisdn=27820000075"
    "&start_time=20261205000000&end_time=20261205235959"
)
START = datetime(2026, 12, 5, 22, 0, 0, tzinfo=timezone.utc)


class FakeRepository:
    def __init__(self, rows):
        self.rows = rows

    def fetch_usage(self, msisdn, start_time, end_time):
        return self.rows


def _client(rows):
    app.dependency_overrides[authenticate_user] = lambda: "tester"
    app.dependency_overrides[get_usage_repository] = (
        lambda: FakeRepository(rows)
    )
    return TestClient(app)


def teardown_function():
    app.dependency_overrides.clear()


def test_returns_raw_measure_and_wak_total():
    row = SimpleNamespace(
        category="call",
        usage_type="video",
        total=0.385292,
        measure="WAK",
        raw_total=36,
        raw_measure="seconds",
        wak_total=0.385292,
        start_time=START,
    )

    response = _client([row]).get(URL)

    assert response.status_code == 200
    item = response.json()["usage"][0]
    assert item["total"] == 36
    assert item["measure"] == "seconds"
    assert item["wak_total"] == 0.385292
    assert item["start_time"] == "2026-12-05 22:00:00"


def test_falls_back_when_raw_values_missing():
    row = SimpleNamespace(
        category="data",
        usage_type="audio",
        total=7.0,
        measure="WAK",
        start_time=START,
    )

    response = _client([row]).get(URL)

    assert response.status_code == 200
    item = response.json()["usage"][0]
    assert item["total"] == 7.0
    assert item["measure"] == "WAK"
    assert "wak_total" not in item
