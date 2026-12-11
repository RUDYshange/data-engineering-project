"""Unit tests for Member 2 (D3) Day 3 tick consumer & Day 4 stream worker."""

import io
import json
from datetime import datetime, timezone

import pytest

from hvs.consumer.stream_worker import (
    CDR_DATA_TOPIC,
    CDR_VOICE_TOPIC,
    StreamRecord,
    StreamWorkerSkeleton,
    parse_cdr_event,
    rewind_assigned,
)
from hvs.consumer.tick_consumer import TICK_TOPIC, LatestTickState
from hvs.mocks.mock_cdr_producer import (
    GIB_BYTES,
    TEST_MSISDNS,
    generate_mock_data_events,
    generate_mock_voice_events,
)
from shared.json_logging import configure_json_logging


def test_latest_tick_per_pair_kept_in_memory_after_batch() -> None:
    state = LatestTickState()
    assert state.is_ready() is False

    batch = [
        {
            "timestamp": "2024-01-01 00:00:00.500000",
            "pair_name": "MRVZAR",
            "bid_price": 1.40,
            "ask_price": 1.42,
            "spread": 0.02,
        },
        {
            "timestamp": "2024-01-01 00:00:00.500000",
            "pair_name": "WAKMRV",
            "bid_price": 2.80,
            "ask_price": 2.84,
            "spread": 0.04,
        },
        {
            "timestamp": "2024-01-01 00:00:01.000000",
            "pair_name": "MRVZAR",
            "bid_price": 1.99,
            "ask_price": 2.01,
            "spread": 0.02,
        },
        {
            "timestamp": "2024-01-01 00:00:01.000000",
            "pair_name": "WAKMRV",
            "bid_price": 3.48,
            "ask_price": 3.52,
            "spread": 0.04,
        },
    ]

    count = state.consume_batch(batch)

    assert count == 4
    assert state.is_ready() is True
    assert (
        state.latest_ticks["MRVZAR"]["timestamp"]
        == "2024-01-01 00:00:01.000000"
    )
    assert state.latest_ticks["MRVZAR"]["bid_price"] == pytest.approx(1.99)
    assert state.latest_mid_prices["MRVZAR"] == pytest.approx(2.00)

    assert (
        state.latest_ticks["WAKMRV"]["timestamp"]
        == "2024-01-01 00:00:01.000000"
    )
    assert state.latest_ticks["WAKMRV"]["bid_price"] == pytest.approx(3.48)
    assert state.latest_mid_prices["WAKMRV"] == pytest.approx(3.50)


def test_tick_batch_emits_structured_json_log() -> None:
    stream = io.StringIO()
    configure_json_logging(stream=stream)

    state = LatestTickState()
    state.consume_batch(
        [
            {
                "timestamp": "2024-01-01 00:00:02.000000",
                "pair_name": "MRVZAR",
                "bid_price": 2.00,
                "ask_price": 2.02,
                "spread": 0.02,
            }
        ]
    )

    raw_lines = stream.getvalue().strip().splitlines()
    lines = [json.loads(line) for line in raw_lines]
    assert len(lines) == 1
    assert lines[0]["message"] == "Consumed forex tick batch"
    assert lines[0]["batch_size"] == 1
    assert lines[0]["pairs_updated"] == ["MRVZAR"]
    assert lines[0]["fx_ready"] is False


def test_unsupported_pair_raises_value_error() -> None:
    state = LatestTickState()
    with pytest.raises(ValueError, match="Unsupported currency pair"):
        state.update(
            {
                "timestamp": "2024-01-01 00:00:00.000000",
                "pair_name": "USDZAR",
                "bid_price": 18.0,
                "ask_price": 18.1,
            }
        )


def test_day2_sample_cdr_events_parsed_into_worker_structure() -> None:
    base_time = datetime(2024, 1, 1, 0, 15, 0, tzinfo=timezone.utc)
    data_payload = generate_mock_data_events(
        count=1,
        base_time=base_time,
        seed=42,
        source_file="cdr_data_20240101_000000.csv",
    )[0]
    voice_payload = generate_mock_voice_events(
        count=1,
        base_time=base_time,
        seed=42,
        source_file="cdr_voice_20240101_000000.csv",
    )[0]

    parsed_data = parse_cdr_event(
        CDR_DATA_TOPIC,
        data_payload,
        partition=0,
        offset=10,
        ingested_at_ms=100,
    )
    parsed_voice = parse_cdr_event(
        CDR_VOICE_TOPIC,
        voice_payload,
        partition=1,
        offset=20,
        ingested_at_ms=200,
    )

    assert parsed_data.event_id == "cdr_data_20240101_000000.csv:1"
    assert parsed_data.msisdn == TEST_MSISDNS[0]
    assert parsed_data.category == "data"
    assert parsed_data.usage_type == "video"
    assert parsed_data.total_bytes == GIB_BYTES
    assert parsed_data.bucket_start == datetime(
        2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc
    )

    assert parsed_voice.event_id == "cdr_voice_20240101_000000.csv:1"
    assert parsed_voice.msisdn == TEST_MSISDNS[0]
    assert parsed_voice.category == "call"
    assert parsed_voice.usage_type == "voice"
    assert parsed_voice.call_duration_sec == 60
    assert parsed_voice.bucket_start == datetime(
        2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc
    )


def test_stream_skeleton_consume_aggregate_flush_and_logs() -> None:
    stream = io.StringIO()
    configure_json_logging(stream=stream)

    base_time = datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    data_event = generate_mock_data_events(
        count=1, base_time=base_time, seed=42, source_file="data.csv"
    )[0]
    voice_event = generate_mock_voice_events(
        count=1, base_time=base_time, seed=42, source_file="voice.csv"
    )[0]

    records = [
        StreamRecord(
            topic=TICK_TOPIC,
            value={
                "timestamp": "2024-01-01 00:00:01.000000",
                "pair_name": "MRVZAR",
                "bid_price": 1.99,
                "ask_price": 2.01,
                "spread": 0.02,
            },
        ),
        StreamRecord(
            topic=TICK_TOPIC,
            value={
                "timestamp": "2024-01-01 00:00:01.000000",
                "pair_name": "WAKMRV",
                "bid_price": 3.48,
                "ask_price": 3.52,
                "spread": 0.04,
            },
        ),
        StreamRecord(
            topic=CDR_DATA_TOPIC,
            value=data_event,
            partition=0,
            offset=1,
            timestamp=1704067230000,
        ),
        # Duplicate event_id should be ignored during aggregate
        StreamRecord(
            topic=CDR_DATA_TOPIC,
            value=data_event,
            partition=0,
            offset=2,
            timestamp=1704067231000,
        ),
        StreamRecord(
            topic=CDR_VOICE_TOPIC,
            value=voice_event,
            partition=1,
            offset=1,
            timestamp=1704067245000,
        ),
        # Malformed record should be logged and skipped, not crash batch
        StreamRecord(
            topic=CDR_DATA_TOPIC,
            value={"event_id": "bad.csv:1", "data": {}},
            partition=0,
            offset=3,
        ),
    ]

    worker = StreamWorkerSkeleton(brokers=["localhost:19092"])
    parsed, ticks_applied, skipped = worker.consume(records)
    assert len(parsed) == 3
    assert ticks_applied == 2
    assert skipped == 1
    assert worker.tick_state.is_ready() is True

    applied = worker.aggregate(parsed)
    assert applied == 2

    flushed = worker.flush()
    assert len(flushed) == 2
    # Running totals stay in memory; only dirty buckets are emitted.
    assert len(worker.buckets) == 2
    assert worker.has_dirty() is False
    assert worker.flush() == []

    by_category = {row["category"]: row for row in flushed}
    assert by_category["data"]["raw_total"] == GIB_BYTES
    assert by_category["data"]["raw_measure"] == "bytes"
    assert by_category["data"]["event_count"] == 1
    assert by_category["data"]["fx_ready"] is True
    assert by_category["data"]["zar_total"] == pytest.approx(49.0)
    assert by_category["data"]["wak_total"] == pytest.approx(7.0)
    assert by_category["data"]["measure"] == "WAK"
    assert by_category["call"]["zar_total"] == pytest.approx(1.0)
    assert by_category["call"]["raw_total"] == 60
    assert by_category["call"]["raw_measure"] == "seconds"

    log_records = [
        json.loads(line) for line in stream.getvalue().strip().splitlines()
    ]
    messages = [entry["message"] for entry in log_records]
    assert "Consumed forex tick batch" in messages
    assert "Consumed stream message batch" in messages
    assert "Flushed stream aggregation batch" in messages


# ---------------------------------------------------------------- Day 6/7
BASE = datetime(2024, 1, 1, 0, 15, 0, tzinfo=timezone.utc)


def _ticks(mrvzar: float = 2.0, wakmrv: float = 3.5) -> list[StreamRecord]:
    spread = 0.02
    return [
        StreamRecord(
            topic=TICK_TOPIC,
            value={
                "timestamp": "2024-01-01 00:00:01.000000",
                "pair_name": pair,
                "bid_price": mid - spread / 2,
                "ask_price": mid + spread / 2,
                "spread": spread,
            },
        )
        for pair, mid in (("MRVZAR", mrvzar), ("WAKMRV", wakmrv))
    ]


def _data(event_id: str, msisdn: str, when: datetime, up: int, down: int,
          ts: int = 1_000) -> StreamRecord:
    return StreamRecord(
        topic=CDR_DATA_TOPIC,
        value={
            "event_id": event_id,
            "source_file": event_id.split(":")[0],
            "row_number": int(event_id.split(":")[1]),
            "data": {
                "msisdn": msisdn,
                "tower_id": "T1",
                "up_bytes": up,
                "down_bytes": down,
                "data_type": "video",
                "event_datetime": when.strftime("%Y-%m-%dT%H:%M:%S.%f"),
            },
        },
        partition=0,
        timestamp=ts,
    )


def _voice(event_id: str, msisdn: str, when: datetime, secs: int,
           ts: int = 1_000) -> StreamRecord:
    return StreamRecord(
        topic=CDR_VOICE_TOPIC,
        value={
            "event_id": event_id,
            "source_file": event_id.split(":")[0],
            "row_number": int(event_id.split(":")[1]),
            "data": {
                "msisdn": msisdn,
                "tower_id": "T1",
                "call_type": "voice",
                "call_duration_sec": secs,
                "start_time": when.strftime("%Y-%m-%dT%H:%M:%S.%f"),
            },
        },
        partition=1,
        timestamp=ts,
    )


def _worker() -> StreamWorkerSkeleton:
    return StreamWorkerSkeleton(brokers=["localhost:19092"])


def test_running_totals_accumulate_across_flushes() -> None:
    worker = _worker()
    worker.process_batch(_ticks())
    first = worker.process_batch(
        [_data("a.csv:1", "27820000001", BASE, GIB_BYTES // 2, 0)]
    )
    second = worker.process_batch(
        [_data("a.csv:2", "27820000001", BASE, GIB_BYTES // 2, 0)]
    )
    assert first[0]["raw_total"] == GIB_BYTES // 2
    # Absolute total, not an increment (Decision 5).
    assert second[0]["raw_total"] == GIB_BYTES
    assert second[0]["event_count"] == 2


def test_only_dirty_buckets_are_flushed() -> None:
    worker = _worker()
    worker.process_batch(_ticks())
    worker.process_batch([_data("a.csv:1", "27820000001", BASE, 10, 0)])
    out = worker.process_batch([_data("a.csv:2", "27820000002", BASE, 5, 0)])
    assert [r["msisdn"] for r in out] == ["27820000002"]


def test_hour_buckets_split_by_utc_hour() -> None:
    worker = _worker()
    worker.process_batch(_ticks())
    out = worker.process_batch(
        [
            _data("a.csv:1", "27820000001", BASE, 10, 0),
            _data("a.csv:2", "27820000001", BASE.replace(hour=1), 20, 0),
        ]
    )
    starts = sorted(r["start_time"] for r in out)
    assert starts == [
        "2024-01-01T00:00:00+00:00",
        "2024-01-01T01:00:00+00:00",
    ]


def test_replayed_event_id_is_not_counted_twice() -> None:
    worker = _worker()
    worker.process_batch(_ticks())
    rec = _data("a.csv:1", "27820000001", BASE, 100, 0)
    worker.process_batch([rec])
    again = worker.process_batch([rec])
    assert again == []
    bucket = next(iter(worker.buckets.values()))
    assert bucket.raw_total == 100


def test_late_event_reflushes_its_window() -> None:
    worker = _worker()
    worker.process_batch(_ticks())
    worker.process_batch(
        [
            _data("a.csv:1", "27820000001", BASE, 100, 0),
            _data("a.csv:2", "27820000001", BASE.replace(hour=2), 1, 0),
        ]
    )
    cdr, _, _ = worker.consume(
        [_data("a.csv:3", "27820000001", BASE, 50, 0)]
    )
    worker.aggregate(cdr)
    assert worker.late_pending is True
    out = worker.flush()
    assert len(out) == 1
    assert out[0]["start_time"] == "2024-01-01T00:00:00+00:00"
    assert out[0]["raw_total"] == 150
    assert worker.late_pending is False
    assert worker.late_event_count == 1


def test_sigterm_flush_emits_open_windows() -> None:
    worker = _worker()
    cdr, _, _ = worker.consume(
        _ticks() + [_data("a.csv:1", "27820000001", BASE, 100, 0)]
    )
    worker.aggregate(cdr)
    worker.stop()
    assert worker.running is False
    out = worker.flush()
    assert len(out) == 1 and out[0]["raw_total"] == 100


def test_plan_vectors_through_the_worker() -> None:
    worker = _worker()
    worker.process_batch(_ticks(mrvzar=2.0, wakmrv=3.5))
    out = worker.process_batch(
        [
            _data("a.csv:1", "27820000001", BASE, GIB_BYTES, 0),
            _voice("v.csv:1", "27820000001", BASE, 90),
        ]
    )
    by = {r["category"]: r for r in out}
    assert by["data"]["zar_total"] == pytest.approx(49.0)
    assert by["data"]["wak_total"] == pytest.approx(7.0)
    assert by["call"]["zar_total"] == pytest.approx(1.5)
    assert by["call"]["wak_total"] == pytest.approx(1.5 / 7.0)


def test_twelve_zar_is_two_wak_at_2_and_3() -> None:
    worker = _worker()
    worker.process_batch(_ticks(mrvzar=2.0, wakmrv=3.0))
    out = worker.process_batch(
        [_voice("v.csv:1", "27820000001", BASE, 720)]
    )
    assert out[0]["zar_total"] == pytest.approx(12.0)
    assert out[0]["wak_total"] == pytest.approx(2.0)


def test_events_are_held_until_both_ticks_arrive() -> None:
    worker = _worker()
    only_one = _ticks()[:1]
    out = worker.process_batch(
        only_one + [_data("a.csv:1", "27820000001", BASE, 100, 0)]
    )
    assert out == []
    assert worker.has_dirty() is True
    assert worker.held_bucket_count == 1
    worker.consume(_ticks()[1:])
    released = worker.flush()
    assert len(released) == 1
    assert worker.has_dirty() is False


def test_bad_tick_is_skipped_and_worker_keeps_running() -> None:
    worker = _worker()
    bad = [
        StreamRecord(
            topic=TICK_TOPIC,
            value={"pair_name": "USDZAR", "bid_price": 1, "ask_price": 2,
                   "timestamp": "x"},
        ),
        StreamRecord(
            topic=TICK_TOPIC,
            value={"pair_name": "MRVZAR", "bid_price": -1, "ask_price": 2,
                   "timestamp": "x"},
        ),
    ]
    _cdr, applied, skipped = worker.consume(bad + _ticks())
    assert applied == 2
    assert skipped == 2
    assert worker.tick_state.is_ready() is True


def test_sla_elapsed_ms_is_logged_on_flush() -> None:
    stream = io.StringIO()
    configure_json_logging(stream=stream)
    worker = _worker()
    worker.process_batch(_ticks())
    cdr, _, _ = worker.consume(
        [_data("a.csv:1", "27820000001", BASE, 100, 0, ts=1_000)]
    )
    worker.aggregate(cdr)
    out = worker.flush(now_ms=6_000)
    assert out[0]["sla_elapsed_ms"] == 5_000
    flush_logs = [
        json.loads(line)
        for line in stream.getvalue().strip().splitlines()
        if "Flushed stream aggregation batch" in line
    ]
    assert flush_logs[-1]["sla_elapsed_ms"] == 5_000


def test_failed_sink_keeps_buckets_dirty_for_retry() -> None:
    calls: list[int] = []

    def flaky(rows: list[dict]) -> None:
        calls.append(len(rows))
        if len(calls) == 1:
            raise RuntimeError("scylla down")

    worker = StreamWorkerSkeleton(brokers=["x"], sink=flaky)
    worker.process_batch(_ticks())
    cdr, _, _ = worker.consume(
        [_data("a.csv:1", "27820000001", BASE, 100, 0)]
    )
    worker.aggregate(cdr)
    assert worker.flush() == []
    assert worker.last_flush_ok is False
    assert worker.has_dirty() is True
    retried = worker.flush()
    assert len(retried) == 1
    assert worker.last_flush_ok is True
    assert worker.has_dirty() is False


def test_rewind_assigned_seeks_every_partition_to_beginning() -> None:
    class FakeConsumer:
        def __init__(self) -> None:
            self.seeked: tuple = ()

        def seek_to_beginning(self, *partitions) -> None:
            self.seeked = partitions

    fake = FakeConsumer()
    assert rewind_assigned(fake, ["p0", "p1", "t0"]) == 3
    assert fake.seeked == ("p0", "p1", "t0")
    assert rewind_assigned(fake, []) == 0
