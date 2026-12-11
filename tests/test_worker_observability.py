"""Metrics and healthcheck for the stream worker (plan Day 13 and 14)."""

from __future__ import annotations

import os
import time

import pytest

from hvs import health
from tests.test_stream import BASE, _data, _ticks, _worker

prometheus_client = pytest.importorskip("prometheus_client")


def _value(name: str) -> float:
    value = prometheus_client.REGISTRY.get_sample_value(name)
    return 0.0 if value is None else value


def test_health_file_missing_is_unhealthy(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HEALTH_FILE", str(tmp_path / "alive"))
    assert health.is_healthy() is False


def test_touch_makes_worker_healthy(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HEALTH_FILE", str(tmp_path / "alive"))
    health.touch()
    assert health.is_healthy() is True


def test_stale_heartbeat_is_unhealthy(tmp_path, monkeypatch) -> None:
    path = tmp_path / "alive"
    monkeypatch.setenv("HEALTH_FILE", str(path))
    health.touch()
    old = time.time() - 120
    os.utime(path, (old, old))
    assert health.is_healthy() is False
    assert health.is_healthy(max_age_sec=300) is True


def test_flush_updates_metrics() -> None:
    worker = _worker()
    worker.sink = lambda rows: None
    before_flushes = _value("hvs_flushes_total")
    before_rows = _value("hvs_scylla_rows_written_total")
    worker.process_batch(_ticks())
    worker.process_batch([_data("m.csv:1", "27820000001", BASE, 10, 0)])
    assert _value("hvs_flushes_total") == before_flushes + 1
    assert _value("hvs_scylla_rows_written_total") == before_rows + 1
    assert _value("hvs_last_flush_timestamp_seconds") > 0


def test_failed_sink_counts_a_failure() -> None:
    worker = _worker()

    def broken(_rows) -> None:
        raise RuntimeError("scylla down")

    worker.sink = broken
    before = _value("hvs_scylla_write_failures_total")
    worker.process_batch(_ticks())
    worker.process_batch([_data("m.csv:2", "27820000002", BASE, 10, 0)])
    assert _value("hvs_scylla_write_failures_total") == before + 1


def test_late_event_counts_in_metrics() -> None:
    worker = _worker()
    worker.process_batch(_ticks())
    worker.process_batch([_data("m.csv:3", "27820000003", BASE, 10, 0)])
    before = _value("hvs_late_events_total")
    worker.process_batch([_data("m.csv:4", "27820000003", BASE, 5, 0)])
    assert _value("hvs_late_events_total") == before + 1
