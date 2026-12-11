"""Member 2 (D3) Day 3 Forex Tick Consumer: tracks MRVZAR and WAKMRV ticks."""

from __future__ import annotations

import json
import os
import signal
from dataclasses import dataclass, field
from typing import Any, Iterable

from hvs.billing import calculate_mid_price
from shared.json_logging import get_json_logger

logger = get_json_logger(__name__)

DEFAULT_BROKERS = "localhost:19092,localhost:29092,localhost:39092"
TICK_TOPIC = os.getenv("TICK_TOPIC", "tick-data")
TICK_CONSUMER_GROUP = os.getenv("TICK_CONSUMER_GROUP", "d3-tick-consumer")
SUPPORTED_PAIRS = ("MRVZAR", "WAKMRV")


@dataclass
class LatestTickState:
    """In-memory store holding the latest tick and mid-price per FX pair."""

    latest_ticks: dict[str, dict[str, Any]] = field(default_factory=dict)
    latest_mid_prices: dict[str, float] = field(default_factory=dict)

    def update(self, tick: dict[str, Any]) -> float:
        """Validate and store the latest tick for a supported currency pair."""
        pair = str(tick.get("pair_name", "")).upper()
        if pair not in SUPPORTED_PAIRS:
            raise ValueError(f"Unsupported currency pair: {pair!r}")

        bid_price = float(tick["bid_price"])
        ask_price = float(tick["ask_price"])
        mid_price = calculate_mid_price(bid_price, ask_price)

        normalized = {
            "timestamp": str(tick["timestamp"]),
            "pair_name": pair,
            "bid_price": bid_price,
            "ask_price": ask_price,
            "spread": round(ask_price - bid_price, 6),
            "mid_price": mid_price,
        }
        self.latest_ticks[pair] = normalized
        self.latest_mid_prices[pair] = mid_price
        return mid_price

    def is_ready(self) -> bool:
        """Return True once both MRVZAR and WAKMRV ticks have been seen."""
        return all(pair in self.latest_mid_prices for pair in SUPPORTED_PAIRS)

    def consume_batch(self, ticks: Iterable[dict[str, Any]]) -> int:
        """Apply a batch of ticks and emit a single JSON batch log."""
        processed = 0
        skipped = 0
        pairs_updated: list[str] = []

        for tick in ticks:
            try:
                self.update(tick)
            except (KeyError, TypeError, ValueError) as exc:
                # One bad tick must not stop the worker.
                skipped += 1
                logger.warning(
                    "Skipping invalid forex tick",
                    extra={"error": str(exc)},
                )
                continue
            pair = str(tick["pair_name"]).upper()
            if pair not in pairs_updated:
                pairs_updated.append(pair)
            processed += 1

        if processed > 0:
            logger.info(
                "Consumed forex tick batch",
                extra={
                    "batch_size": processed,
                    "skipped": skipped,
                    "pairs_updated": pairs_updated,
                    "latest_mid_prices": dict(self.latest_mid_prices),
                    "fx_ready": self.is_ready(),
                },
            )
        return processed


class ForexTickConsumer:
    """Redpanda consumer for tick-data with dedicated consumer group."""

    def __init__(
        self,
        brokers: list[str],
        topic: str = TICK_TOPIC,
        group_id: str = TICK_CONSUMER_GROUP,
        max_messages: int | None = None,
    ) -> None:
        self.brokers = brokers
        self.topic = topic
        self.group_id = group_id
        self.max_messages = max_messages
        self.state = LatestTickState()
        self.running = True

    def stop(self, *_args: Any) -> None:
        """Handle SIGTERM/SIGINT cleanly."""
        logger.info("Shutdown signal received; stopping forex tick consumer")
        self.running = False

    def run(self) -> int:
        """Poll tick-data from Redpanda and maintain latest rates in memory."""
        from kafka import KafkaConsumer

        signal.signal(signal.SIGTERM, self.stop)
        signal.signal(signal.SIGINT, self.stop)

        consumer = KafkaConsumer(
            self.topic,
            bootstrap_servers=self.brokers,
            group_id=self.group_id,
            auto_offset_reset="earliest",
            enable_auto_commit=False,
            value_deserializer=lambda raw: json.loads(raw.decode("utf-8")),
            consumer_timeout_ms=500,
        )

        total_consumed = 0
        logger.info(
            "Forex tick consumer started",
            extra={
                "brokers": self.brokers,
                "topic": self.topic,
                "group_id": self.group_id,
            },
        )

        try:
            while self.running:
                records = consumer.poll(timeout_ms=500, max_records=500)
                batch: list[dict[str, Any]] = []
                for messages in records.values():
                    for msg in messages:
                        batch.append(msg.value)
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
                    self.state.consume_batch(batch)
                    consumer.commit()
        finally:
            consumer.close()
            logger.info(
                "Forex tick consumer stopped",
                extra={
                    "total_consumed": total_consumed,
                    "latest_mid_prices": dict(self.state.latest_mid_prices),
                },
            )

        return total_consumed


def main() -> None:
    brokers = [
        b.strip()
        for b in os.getenv("REDPANDA_BROKERS", DEFAULT_BROKERS).split(",")
        if b.strip()
    ]
    worker = ForexTickConsumer(brokers=brokers)
    worker.run()


if __name__ == "__main__":
    main()
