"""Member 2 (D3) stream worker: CDR + forex tick topics, windows, pricing."""

from __future__ import annotations

import argparse
import json
import os
import signal
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Iterable, Literal

from hvs.billing import (
    calculate_data_cost_zar,
    calculate_voice_cost_zar,
    convert_zar_to_wak,
)

from hvs import health, metrics
from hvs.consumer.tick_consumer import (
    DEFAULT_BROKERS,
    TICK_TOPIC,
    LatestTickState,
)
from shared.json_logging import get_json_logger

logger = get_json_logger(__name__)

CDR_DATA_TOPIC = os.getenv("CDR_DATA_TOPIC", "cdr-data-events")
CDR_VOICE_TOPIC = os.getenv("CDR_VOICE_TOPIC", "cdr-voice-events")
STREAM_CONSUMER_GROUP = os.getenv(
    "STREAM_CONSUMER_GROUP", "d3-hvs-stream-worker"
)
# Decision 6: flush dirty windows every 10-15 s.
FLUSH_INTERVAL_SEC = float(os.getenv("FLUSH_INTERVAL_SEC", "10"))
# Decision 7: warn when the latest forex tick is older than this.
FX_STALE_THRESHOLD_SEC = float(os.getenv("FX_STALE_THRESHOLD_SEC", "300"))
# Decision 3: the end-to-end SLA.
SLA_LIMIT_MS = 60_000
# Totals live in memory, so on start-up the worker re-reads every topic
# from the earliest offset and rebuilds them. Duplicates are ignored by
# event_id and writes are absolute, so this is safe and also restores
# the latest forex ticks that were committed by an earlier run.
REBUILD_FROM_EARLIEST = (
    os.getenv("REBUILD_FROM_EARLIEST", "true").lower() == "true"
)


def parse_utc_timestamp(value: str) -> datetime:
    """Parse an ISO-8601 timestamp string into a UTC-aware datetime."""
    if not value or not isinstance(value, str):
        raise ValueError("Timestamp must be a non-empty string.")
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def floor_hour_utc(dt: datetime) -> datetime:
    """Truncate a datetime to its 1-hour UTC bucket start (Decision #4)."""
    utc_dt = (
        dt.replace(tzinfo=timezone.utc)
        if dt.tzinfo is None
        else dt.astimezone(timezone.utc)
    )
    return utc_dt.replace(minute=0, second=0, microsecond=0)


@dataclass(frozen=True)
class ParsedCdrEvent:
    """Normalized CDR event structure shared by consume, aggregate, flush."""

    event_id: str
    msisdn: str
    category: Literal["data", "call"]
    usage_type: str
    event_time: datetime
    bucket_start: datetime
    up_bytes: int = 0
    down_bytes: int = 0
    total_bytes: int = 0
    call_duration_sec: int = 0
    topic: str = ""
    partition: int | None = None
    offset: int | None = None
    ingested_at_ms: int | None = None


@dataclass
class StreamRecord:
    """Minimal Kafka message wrapper for decoupled unit testing."""

    topic: str
    value: dict[str, Any]
    partition: int | None = None
    offset: int | None = None
    timestamp: int | None = None


def _extract_cdr_fields(payload: dict[str, Any]) -> dict[str, Any]:
    """Support M1's nested 'data' envelope as well as flat CDR payloads."""
    nested = payload.get("data")
    if isinstance(nested, dict):
        return nested
    return payload


def parse_cdr_event(
    topic: str,
    payload: dict[str, Any],
    partition: int | None = None,
    offset: int | None = None,
    ingested_at_ms: int | None = None,
) -> ParsedCdrEvent:
    """Parse a raw Redpanda CDR JSON message into a ParsedCdrEvent."""
    if not isinstance(payload, dict):
        raise ValueError("CDR payload must be a JSON object.")

    fields = _extract_cdr_fields(payload)
    event_id = str(payload.get("event_id") or "").strip()
    msisdn = str(fields.get("msisdn") or "").strip()
    if not event_id or not msisdn:
        raise ValueError("CDR payload missing required event_id or msisdn.")

    if topic == CDR_DATA_TOPIC:
        up_bytes = int(fields["up_bytes"])
        down_bytes = int(fields["down_bytes"])
        if up_bytes < 0 or down_bytes < 0:
            raise ValueError("CDR data byte counts cannot be negative.")
        usage_type = str(fields["data_type"]).strip()
        if not usage_type:
            raise ValueError("CDR data payload missing data_type.")
        event_time = parse_utc_timestamp(str(fields["event_datetime"]))
        return ParsedCdrEvent(
            event_id=event_id,
            msisdn=msisdn,
            category="data",
            usage_type=usage_type,
            event_time=event_time,
            bucket_start=floor_hour_utc(event_time),
            up_bytes=up_bytes,
            down_bytes=down_bytes,
            total_bytes=up_bytes + down_bytes,
            topic=topic,
            partition=partition,
            offset=offset,
            ingested_at_ms=ingested_at_ms,
        )

    if topic == CDR_VOICE_TOPIC:
        duration_sec = int(fields["call_duration_sec"])
        if duration_sec < 0:
            raise ValueError("CDR call_duration_sec cannot be negative.")
        usage_type = str(fields["call_type"]).strip()
        if not usage_type:
            raise ValueError("CDR voice payload missing call_type.")
        event_time = parse_utc_timestamp(str(fields["start_time"]))
        return ParsedCdrEvent(
            event_id=event_id,
            msisdn=msisdn,
            category="call",
            usage_type=usage_type,
            event_time=event_time,
            bucket_start=floor_hour_utc(event_time),
            call_duration_sec=duration_sec,
            topic=topic,
            partition=partition,
            offset=offset,
            ingested_at_ms=ingested_at_ms,
        )

    raise ValueError(f"Unsupported CDR topic: {topic!r}")


@dataclass
class WindowBucket:
    """In-memory accumulator per (msisdn, start_time, category, usage_type)."""

    msisdn: str
    start_time: datetime
    category: Literal["data", "call"]
    usage_type: str
    raw_measure: Literal["bytes", "seconds"]
    raw_total: int = 0
    seen_event_ids: set[str] = field(default_factory=set)
    first_ingested_at_ms: int | None = None
    # Changed since the last successful flush (needs writing).
    dirty: bool = False
    # Earliest Redpanda timestamp among events not yet flushed (for SLA).
    pending_first_ingested_at_ms: int | None = None
    # True once this window has been flushed at least once.
    flushed_once: bool = False

    def add(self, event: ParsedCdrEvent) -> bool:
        """Accumulate event quantities once per event_id; True if new."""
        if event.event_id in self.seen_event_ids:
            return False
        self.seen_event_ids.add(event.event_id)
        if event.category == "data":
            self.raw_total += event.total_bytes
        else:
            self.raw_total += event.call_duration_sec
        self.dirty = True
        if event.ingested_at_ms is not None:
            if (
                self.first_ingested_at_ms is None
                or event.ingested_at_ms < self.first_ingested_at_ms
            ):
                self.first_ingested_at_ms = event.ingested_at_ms
            if (
                self.pending_first_ingested_at_ms is None
                or event.ingested_at_ms < self.pending_first_ingested_at_ms
            ):
                self.pending_first_ingested_at_ms = event.ingested_at_ms
        return True


def rewind_assigned(consumer: Any, assigned: Iterable[Any]) -> int:
    """Seek the given partitions to their earliest offset."""
    partitions = list(assigned)
    if partitions:
        consumer.seek_to_beginning(*partitions)
        logger.info(
            "Rewound partitions to rebuild in-memory state",
            extra={"partition_count": len(partitions)},
        )
    return len(partitions)


class StreamWorkerSkeleton:
    """Stream worker: consume, aggregate (running totals), price, flush.

    Buckets keep running totals for the life of the process and only
    the buckets changed since the last flush ("dirty") are emitted, as
    absolute totals (Decision 5). Day 8 plugs the ScyllaDB write in
    through ``sink``; offsets are committed only after a flush succeeds.
    """

    def __init__(
        self,
        brokers: list[str] | None = None,
        data_topic: str = CDR_DATA_TOPIC,
        voice_topic: str = CDR_VOICE_TOPIC,
        tick_topic: str = TICK_TOPIC,
        group_id: str = STREAM_CONSUMER_GROUP,
        max_messages: int | None = None,
        flush_interval_sec: float = FLUSH_INTERVAL_SEC,
        fx_stale_threshold_sec: float = FX_STALE_THRESHOLD_SEC,
        sink: Callable[[list[dict[str, Any]]], None] | None = None,
    ) -> None:
        self.brokers = brokers or [DEFAULT_BROKERS]
        self.data_topic = data_topic
        self.voice_topic = voice_topic
        self.tick_topic = tick_topic
        self.group_id = group_id
        self.max_messages = max_messages
        self.tick_state = LatestTickState()
        self.buckets: dict[
            tuple[str, datetime, str, str], WindowBucket
        ] = {}
        self.running = True
        self.flush_interval_sec = flush_interval_sec
        self.fx_stale_threshold_sec = fx_stale_threshold_sec
        self.sink = sink
        self.tick_seen_at: float | None = None
        self.late_pending = False
        self.late_event_count = 0
        self.held_bucket_count = 0
        self.last_flush_ok = True

    def stop(self, *_args: Any) -> None:
        """Handle SIGTERM/SIGINT cleanly."""
        logger.info("Shutdown signal received; stopping stream worker")
        self.running = False

    def consume(
        self, records: Iterable[StreamRecord]
    ) -> tuple[list[ParsedCdrEvent], int, int]:
        """Step 1 (consume): route ticks to LatestTickState & parse CDRs."""
        cdr_events: list[ParsedCdrEvent] = []
        tick_batch: list[dict[str, Any]] = []
        skipped = 0

        for rec in records:
            try:
                if rec.topic == self.tick_topic:
                    tick_batch.append(rec.value)
                elif rec.topic in (self.data_topic, self.voice_topic):
                    cdr_events.append(
                        parse_cdr_event(
                            topic=rec.topic,
                            payload=rec.value,
                            partition=rec.partition,
                            offset=rec.offset,
                            ingested_at_ms=rec.timestamp,
                        )
                    )
                else:
                    skipped += 1
                    logger.warning(
                        "Ignoring record from unexpected topic",
                        extra={"topic": rec.topic},
                    )
            except (KeyError, TypeError, ValueError) as exc:
                skipped += 1
                logger.warning(
                    "Skipping malformed stream record",
                    extra={
                        "topic": rec.topic,
                        "partition": rec.partition,
                        "offset": rec.offset,
                        "error": str(exc),
                    },
                )

        ticks_applied = 0
        if tick_batch:
            ticks_applied = self.tick_state.consume_batch(tick_batch)
            skipped += len(tick_batch) - ticks_applied
            if ticks_applied:
                self.tick_seen_at = time.monotonic()

        total_valid = len(cdr_events) + ticks_applied
        if total_valid > 0 or skipped > 0:
            logger.info(
                "Consumed stream message batch",
                extra={
                    "group_id": self.group_id,
                    "cdr_count": len(cdr_events),
                    "tick_count": ticks_applied,
                    "skipped_count": skipped,
                    "fx_ready": self.tick_state.is_ready(),
                },
            )
        return cdr_events, ticks_applied, skipped

    def aggregate(self, events: Iterable[ParsedCdrEvent]) -> int:
        """Step 2 (aggregate): fold parsed CDR events into bucket state."""
        applied = 0
        for event in events:
            key = (
                event.msisdn,
                event.bucket_start,
                event.category,
                event.usage_type,
            )
            bucket = self.buckets.get(key)
            if bucket is None:
                raw_measure: Literal["bytes", "seconds"] = (
                    "bytes" if event.category == "data" else "seconds"
                )
                bucket = WindowBucket(
                    msisdn=event.msisdn,
                    start_time=event.bucket_start,
                    category=event.category,
                    usage_type=event.usage_type,
                    raw_measure=raw_measure,
                )
                self.buckets[key] = bucket

            was_flushed = bucket.flushed_once
            if bucket.add(event):
                applied += 1
                if was_flushed:
                    # Decision 6: a late event re-flushes its window.
                    self.late_pending = True
                    self.late_event_count += 1
                    metrics.LATE_EVENTS.inc()
        return applied

    def has_dirty(self) -> bool:
        """True while any bucket has changes that are not flushed yet."""
        return any(b.dirty for b in self.buckets.values())

    def _warn_if_fx_stale(self) -> None:
        if self.tick_seen_at is None:
            return
        age = time.monotonic() - self.tick_seen_at
        if age > self.fx_stale_threshold_sec:
            logger.warning(
                "Latest forex tick is stale; using last known rate",
                extra={
                    "tick_age_sec": round(age, 1),
                    "threshold_sec": self.fx_stale_threshold_sec,
                },
            )

    def flush(self, now_ms: int | None = None) -> list[dict[str, Any]]:
        """Step 3 (flush): price dirty buckets and emit absolute totals.

        Returns the emitted rows. Returns [] when nothing is dirty, when
        events are held because a forex tick is missing (Decision 7), or
        when the sink failed (the buckets stay dirty and are retried).
        """
        dirty_keys = sorted(k for k, b in self.buckets.items() if b.dirty)
        if not dirty_keys:
            return []

        if not self.tick_state.is_ready():
            self.held_bucket_count = len(dirty_keys)
            metrics.HELD_BUCKETS.set(self.held_bucket_count)
            logger.warning(
                "Holding events until both MRVZAR and WAKMRV ticks arrive",
                extra={"held_buckets": self.held_bucket_count},
            )
            return []
        self.held_bucket_count = 0
        metrics.HELD_BUCKETS.set(0)
        self._warn_if_fx_stale()

        now = now_ms if now_ms is not None else int(time.time() * 1000)
        fx_snapshot = dict(self.tick_state.latest_mid_prices)
        mrv_zar = fx_snapshot["MRVZAR"]
        wak_mrv = fx_snapshot["WAKMRV"]

        flushed: list[dict[str, Any]] = []
        for key in dirty_keys:
            bucket = self.buckets[key]
            if bucket.category == "data":
                zar_total = calculate_data_cost_zar(bucket.raw_total, 0)
            else:
                zar_total = calculate_voice_cost_zar(bucket.raw_total)
            wak_total = convert_zar_to_wak(zar_total, mrv_zar, wak_mrv)
            sla_ms = (
                now - bucket.pending_first_ingested_at_ms
                if bucket.pending_first_ingested_at_ms is not None
                else None
            )
            flushed.append(
                {
                    "msisdn": bucket.msisdn,
                    "start_time": bucket.start_time.isoformat(),
                    "category": bucket.category,
                    "usage_type": bucket.usage_type,
                    "raw_total": bucket.raw_total,
                    "raw_measure": bucket.raw_measure,
                    "zar_total": zar_total,
                    "wak_total": wak_total,
                    "total": wak_total,
                    "measure": "WAK",
                    "event_count": len(bucket.seen_event_ids),
                    "fx_ready": True,
                    "latest_mid_prices": fx_snapshot,
                    "sla_elapsed_ms": sla_ms,
                }
            )

        if self.sink is not None:
            try:
                self.sink(flushed)
            except Exception as exc:  # noqa: BLE001 - keep worker alive
                self.last_flush_ok = False
                metrics.SINK_FAILURES.inc()
                logger.error(
                    "Flush sink failed; buckets stay dirty for retry",
                    extra={"error": str(exc), "bucket_count": len(flushed)},
                )
                return []

        for key in dirty_keys:
            bucket = self.buckets[key]
            bucket.dirty = False
            bucket.flushed_once = True
            bucket.pending_first_ingested_at_ms = None
        self.last_flush_ok = True
        self.late_pending = False

        slas = [
            r["sla_elapsed_ms"]
            for r in flushed
            if r["sla_elapsed_ms"] is not None
        ]
        max_sla = max(slas) if slas else None
        metrics.FLUSHES.inc()
        metrics.ROWS_WRITTEN.inc(len(flushed))
        metrics.LAST_FLUSH_TS.set(time.time())
        if max_sla is not None:
            metrics.FLUSH_LATENCY_MS.observe(max_sla)
            if max_sla > SLA_LIMIT_MS:
                metrics.SLA_BREACHES.inc()
        logger.info(
            "Flushed stream aggregation batch",
            extra={
                "bucket_count": len(flushed),
                "fx_ready": True,
                "latest_mid_prices": fx_snapshot,
                "sla_elapsed_ms": max_sla,
            },
        )
        if max_sla is not None and max_sla > SLA_LIMIT_MS:
            logger.warning(
                "60 second SLA exceeded",
                extra={"sla_elapsed_ms": max_sla, "limit_ms": SLA_LIMIT_MS},
            )
        return flushed

    def process_batch(
        self, records: Iterable[StreamRecord]
    ) -> list[dict[str, Any]]:
        """Run consume -> aggregate -> flush for a single polled batch."""
        cdr_events, _ticks, _skipped = self.consume(records)
        if cdr_events:
            self.aggregate(cdr_events)
        return self.flush()

    def run(self) -> int:
        """Poll CDR and tick topics from Redpanda under one consumer group."""
        from kafka import KafkaConsumer

        signal.signal(signal.SIGTERM, self.stop)
        signal.signal(signal.SIGINT, self.stop)

        topics = [self.data_topic, self.voice_topic, self.tick_topic]
        consumer = KafkaConsumer(
            bootstrap_servers=self.brokers,
            group_id=self.group_id,
            auto_offset_reset="earliest",
            enable_auto_commit=False,
            value_deserializer=lambda raw: json.loads(raw.decode("utf-8")),
            consumer_timeout_ms=500,
        )
        if REBUILD_FROM_EARLIEST:
            from kafka.consumer.subscription_state import (
                ConsumerRebalanceListener,
            )

            class _Rewind(ConsumerRebalanceListener):
                def on_partitions_revoked(self, revoked: Any) -> None:
                    return None

                def on_partitions_assigned(self, assigned: Any) -> None:
                    rewind_assigned(consumer, assigned)

            consumer.subscribe(topics, listener=_Rewind())
        else:
            consumer.subscribe(topics)

        total_consumed = 0
        last_flush = time.monotonic()
        logger.info(
            "Stream worker started",
            extra={
                "brokers": self.brokers,
                "topics": topics,
                "group_id": self.group_id,
                "flush_interval_sec": self.flush_interval_sec,
            },
        )

        def flush_and_commit() -> None:
            self.flush()
            # Offsets move only when everything polled so far is flushed.
            if not self.has_dirty():
                consumer.commit()

        health.touch()
        try:
            while self.running:
                health.touch()
                polled = consumer.poll(timeout_ms=500, max_records=500)
                batch: list[StreamRecord] = []
                for messages in polled.values():
                    for msg in messages:
                        batch.append(
                            StreamRecord(
                                topic=msg.topic,
                                value=msg.value,
                                partition=msg.partition,
                                offset=msg.offset,
                                timestamp=msg.timestamp,
                            )
                        )
                        total_consumed += 1
                        if (
                            self.max_messages is not None
                            and total_consumed >= self.max_messages
                        ):
                            self.running = False
                            break
                    if not self.running:
                        break

                if batch:
                    cdr_events, _ticks, _skipped = self.consume(batch)
                    if cdr_events:
                        metrics.EVENTS_CONSUMED.inc(len(cdr_events))
                        self.aggregate(cdr_events)

                due = time.monotonic() - last_flush >= self.flush_interval_sec
                if self.late_pending or due:
                    flush_and_commit()
                    last_flush = time.monotonic()
        finally:
            # SIGTERM / SIGINT / max_messages: flush open windows first.
            try:
                flush_and_commit()
            finally:
                consumer.close()
            logger.info(
                "Stream worker stopped",
                extra={
                    "total_consumed": total_consumed,
                    "unflushed_buckets": sum(
                        1 for b in self.buckets.values() if b.dirty
                    ),
                    "latest_mid_prices": dict(
                        self.tick_state.latest_mid_prices
                    ),
                },
            )

        return total_consumed


def main() -> None:
    parser = argparse.ArgumentParser(
        description="D3 stream worker (windows, pricing, flush)."
    )
    parser.add_argument(
        "--max-messages",
        type=int,
        default=None,
        help=(
            "Optional message limit before clean exit "
            "(useful for smoke runs)."
        ),
    )
    parser.add_argument(
        "--no-scylla",
        action="store_true",
        help="Do not write to ScyllaDB (dry run).",
    )
    args = parser.parse_args()
    metrics.start_metrics_server()

    brokers = [
        b.strip()
        for b in os.getenv("REDPANDA_BROKERS", DEFAULT_BROKERS).split(",")
        if b.strip()
    ]
    sink = None
    if not args.no_scylla:
        from hvs.storage.scylla_sink import ScyllaUsageSink

        sink = ScyllaUsageSink()
        sink.connect()
    worker = StreamWorkerSkeleton(
        brokers=brokers, max_messages=args.max_messages, sink=sink
    )
    try:
        worker.run()
    finally:
        if sink is not None:
            sink.close()


if __name__ == "__main__":
    main()
