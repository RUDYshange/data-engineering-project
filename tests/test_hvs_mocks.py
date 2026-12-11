"""Unit tests for M2 mock producers and ScyllaDB seed/query helpers."""

from __future__ import annotations

import random
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from hvs.mocks.mock_cdr_producer import (
    GIB_BYTES,
    TEST_MSISDNS,
    generate_mock_data_events,
    generate_mock_voice_events,
    publish_events,
)
from hvs.mocks.mock_forex_producer import generate_tick
from hvs.schema.seed_scylla import (
    SAMPLE_ROWS,
    ensure_schema,
    query_sample_usage,
    seed_rows,
)


def test_mock_cdr_data_matches_m1_envelope_and_1gib_vector() -> None:
    base_time = datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    events = generate_mock_data_events(
        count=2,
        base_time=base_time,
        seed=42,
        source_file="cdr_data_test.csv",
    )

    assert len(events) == 2
    first = events[0]
    assert first["event_id"] == "cdr_data_test.csv:1"
    assert first["source_file"] == "cdr_data_test.csv"
    assert first["row_number"] == 1
    assert first["data"]["msisdn"] == TEST_MSISDNS[0]
    assert (
        first["data"]["up_bytes"] + first["data"]["down_bytes"]
        == GIB_BYTES
    )
    assert first["data"]["event_datetime"] == "2024-01-01T00:00:30.000000"


def test_mock_cdr_voice_matches_m1_envelope_and_60s_vector() -> None:
    base_time = datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    events = generate_mock_voice_events(
        count=2,
        base_time=base_time,
        seed=42,
        source_file="cdr_voice_test.csv",
    )

    assert len(events) == 2
    first = events[0]
    assert first["event_id"] == "cdr_voice_test.csv:1"
    assert first["data"]["msisdn"] == TEST_MSISDNS[0]
    assert first["data"]["call_duration_sec"] == 60
    assert first["data"]["start_time"] == "2024-01-01T00:00:45.000000"


def test_publish_events_keys_by_msisdn() -> None:
    base_time = datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    events = generate_mock_data_events(
        count=1,
        base_time=base_time,
        seed=42,
        source_file="cdr_data_test.csv",
    )
    producer = MagicMock()
    meta = SimpleNamespace(topic="cdr-data-events", partition=0, offset=1)
    producer.send.return_value.get.return_value = meta

    publish_events(producer, "cdr-data-events", events, interval_sec=0.0)

    producer.send.assert_called_once_with(
        "cdr-data-events", key=TEST_MSISDNS[0], value=events[0]
    )


def test_mock_forex_tick_fixed_rates() -> None:
    rng = random.Random(1)
    tick_dt = datetime(2024, 1, 1, 0, 0, 1, tzinfo=timezone.utc)

    mrv = generate_tick("MRVZAR", tick_dt, rng, fixed_rates=True)
    wak = generate_tick("WAKMRV", tick_dt, rng, fixed_rates=True)

    assert mrv["bid_price"] == 2.0
    assert wak["bid_price"] == 3.0
    assert mrv["ask_price"] == 2.02
    assert mrv["timestamp"] == "2024-01-01 00:00:01.000000"


def test_ensure_schema_executes_ddl_statements() -> None:
    session = MagicMock()
    ensure_schema(session)
    assert session.execute.call_count == 2
    first_stmt = session.execute.call_args_list[0].args[0]
    second_stmt = session.execute.call_args_list[1].args[0]
    assert "CREATE KEYSPACE IF NOT EXISTS wtc_hvs" in first_stmt
    assert "CREATE TABLE IF NOT EXISTS wtc_hvs.subscriber_usage" in second_stmt


def test_seed_rows_and_query_sample_usage() -> None:
    session = MagicMock()
    cluster = MagicMock()
    cluster.connect.return_value = session
    prepared_stmt = MagicMock()
    session.prepare.return_value = prepared_stmt

    with patch("hvs.schema.seed_scylla.Cluster", return_value=cluster):
        count = seed_rows(["localhost"], port=9042)

    assert count == len(SAMPLE_ROWS)
    assert session.execute.call_count >= len(SAMPLE_ROWS) + 2
    cluster.shutdown.assert_called_once()

    fake_row = SimpleNamespace(
        msisdn="2712345678",
        start_time=datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
        category="data",
        usage_type="video",
        total=7.0,
        measure="WAK",
        raw_total=GIB_BYTES,
        raw_measure="bytes",
        zar_total=49.0,
        wak_total=7.0,
    )
    session.execute.return_value = [fake_row]
    cluster.reset_mock()

    with patch("hvs.schema.seed_scylla.Cluster", return_value=cluster):
        rows = query_sample_usage(["localhost"], port=9042)

    assert len(rows) == 1
    assert rows[0]["msisdn"] == "2712345678"
    assert rows[0]["measure"] == "WAK"
    cluster.shutdown.assert_called_once()
