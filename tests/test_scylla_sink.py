"""Tests for the ScyllaDB sink and the SLA log summary (no database)."""

import json
from datetime import datetime, timezone

import pytest

from hvs.consumer.stream_worker import StreamWorkerSkeleton
from hvs.storage.scylla_sink import ScyllaUsageSink
from scripts.summarize_sla import summarize
from tests.test_stream import BASE, _data, _ticks


class FakeFuture:
    def __init__(self, error=None):
        self.error = error

    def result(self):
        if self.error:
            raise self.error
        return None


class FakeSession:
    def __init__(self, fail=False):
        self.fail = fail
        self.calls = []

    def prepare(self, cql):
        return ("prepared", cql)

    def execute_async(self, stmt, params):
        self.calls.append(params)
        return FakeFuture(RuntimeError("down") if self.fail else None)


def _row(**over):
    row = {
        "msisdn": "27820000001",
        "start_time": "2024-01-01T00:00:00+00:00",
        "category": "data",
        "usage_type": "video",
        "raw_total": 1073741824,
        "raw_measure": "bytes",
        "zar_total": 49.0,
        "wak_total": 7.0,
    }
    row.update(over)
    return row


def test_sink_writes_absolute_totals_with_wak_measure() -> None:
    session = FakeSession()
    sink = ScyllaUsageSink(session=session)
    sink([_row()])
    params = session.calls[0]
    assert params[0] == "27820000001"
    assert params[1] == datetime(2024, 1, 1, tzinfo=timezone.utc)
    assert params[4] == 7.0 and params[5] == "WAK"
    assert params[6] == 1073741824 and params[7] == "bytes"
    assert params[8] == 49.0 and params[9] == 7.0


def test_sink_failure_raises() -> None:
    sink = ScyllaUsageSink(session=FakeSession(fail=True))
    with pytest.raises(RuntimeError):
        sink([_row()])


def test_worker_with_sink_writes_once_and_retries_on_failure() -> None:
    session = FakeSession(fail=True)
    worker = StreamWorkerSkeleton(
        brokers=["x"], sink=ScyllaUsageSink(session=session)
    )
    worker.process_batch(_ticks())
    cdr, _, _ = worker.consume(
        [_data("a.csv:1", "27820000001", BASE, 100, 0)]
    )
    worker.aggregate(cdr)
    assert worker.flush() == []
    assert worker.has_dirty() is True
    session.fail = False
    assert len(worker.flush()) == 1
    assert worker.has_dirty() is False
    assert len(session.calls) == 2


def test_summarize_sla_reports_percentiles() -> None:
    lines = [
        json.dumps(
            {
                "message": "Flushed stream aggregation batch",
                "bucket_count": 2,
                "sla_elapsed_ms": ms,
            }
        )
        for ms in (1000, 2000, 3000, 70000)
    ]
    out = summarize(lines + ["not json"])
    assert out["flushes"] == 4
    assert out["buckets_flushed"] == 8
    assert out["max_ms"] == 70000
    assert out["under_60s"] is False
