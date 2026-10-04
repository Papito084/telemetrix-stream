"""
Main async consumer loop for the Telemetrix processor service.

Architecture
------------
* A thread-pool runs confluent-kafka's synchronous ``Consumer.poll`` in
  ``run_in_executor`` to avoid blocking the event loop.
* Deserialized events flow through:
  1. SlidingWindowBuffer  (per-vehicle metric history)
  2. AnomalyDetector      (Z-Score + absolute threshold checks)
  3. MicrobatchBuffer     (batching for ClickHouse)
* A background asyncio task flushes the MicrobatchBuffer on a timer.
* Detected anomalies are:
  - Written to ClickHouse individually.
  - Published to the anomalies Kafka topic.
  - Broadcast to any WebSocket subscribers via an asyncio.Queue.
* Manual offset commits happen *after* a successful ClickHouse batch write.
"""
from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager

import orjson
from confluent_kafka import Consumer, KafkaError, KafkaException, Message  # type: ignore[import-untyped]
from loguru import logger

from processor.anomaly_detector import AnomalyDetector
from processor.clickhouse_writer import ClickHouseWriter
from processor.config import settings
from processor.kafka_producer import AnomalyProducer
from processor.microbatch import MicrobatchBuffer
from processor.models import AnomalyAlert, TelemetryEvent
from processor.sliding_window import SlidingWindowBuffer

# ---------------------------------------------------------------------------
# Type alias for WebSocket broadcast queue
# ---------------------------------------------------------------------------
AlertQueue = asyncio.Queue[AnomalyAlert]


# ---------------------------------------------------------------------------
# Consumer factory
# ---------------------------------------------------------------------------
def _build_consumer() -> Consumer:
    return Consumer(
        {
            "bootstrap.servers": settings.redpanda_brokers,
            "group.id": settings.consumer_group,
            "auto.offset.reset": "latest",
            "enable.auto.commit": False,
            "fetch.min.bytes": 1,
            "fetch.wait.max.ms": 50,
            "max.poll.interval.ms": 300_000,
            "session.timeout.ms": 30_000,
            "heartbeat.interval.ms": 3_000,
        }
    )


# ---------------------------------------------------------------------------
# Per-message processing
# ---------------------------------------------------------------------------
def _parse_message(msg: Message) -> TelemetryEvent | None:
    """Deserialize a Kafka message into a TelemetryEvent, or return None on error."""
    raw = msg.value()
    if raw is None:
        return None
    try:
        data = orjson.loads(raw)
        return TelemetryEvent.model_validate(data)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to parse message offset={}: {}", msg.offset(), exc)
        return None


# ---------------------------------------------------------------------------
# ProcessorService
# ---------------------------------------------------------------------------
class ProcessorService:
    """
    Orchestrates the consumer poll loop, anomaly detection, microbatch
    flushing, and downstream writes.

    Parameters
    ----------
    alert_queues:
        Zero or more asyncio queues that will receive every AnomalyAlert
        (e.g. WebSocket broadcaster tasks).
    """

    def __init__(self, alert_queues: list[AlertQueue] | None = None) -> None:
        self._alert_queues: list[AlertQueue] = alert_queues or []
        self._window = SlidingWindowBuffer(
            max_window_seconds=settings.sliding_window_seconds * 2
        )
        self._detector = AnomalyDetector(self._window)
        self._microbatch = MicrobatchBuffer(
            microbatch_size=settings.microbatch_size,
            microbatch_interval_ms=settings.microbatch_interval_ms,
        )
        self._ch_writer = ClickHouseWriter()
        self._anomaly_producer = AnomalyProducer()
        self._executor = ThreadPoolExecutor(
            max_workers=settings.writer_threads,
            thread_name_prefix="ch-writer",
        )
        self._consumer_executor = ThreadPoolExecutor(
            max_workers=settings.consumer_threads,
            thread_name_prefix="kafka-poll",
        )
        self._shutdown = asyncio.Event()

        # Metrics counters
        self._msg_count: int = 0
        self._anomaly_count: int = 0
        self._metrics_ts: float = time.monotonic()

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    async def start(self) -> None:
        """Start the consumer loop and background flush task."""
        consumer = _build_consumer()
        consumer.subscribe([settings.topic_raw])
        logger.info(
            "Processor subscribed to topic={} group={}",
            settings.topic_raw,
            settings.consumer_group,
        )

        flush_task = asyncio.create_task(self._flush_loop(), name="microbatch-flush")
        metrics_task = asyncio.create_task(self._metrics_loop(), name="metrics")

        try:
            await self._poll_loop(consumer)
        finally:
            self._shutdown.set()
            flush_task.cancel()
            metrics_task.cancel()
            # Final flush
            await self._do_flush(consumer)
            consumer.close()
            self._anomaly_producer.close()
            self._executor.shutdown(wait=True)
            self._consumer_executor.shutdown(wait=True)
            logger.info("ProcessorService shut down cleanly.")

    def request_shutdown(self) -> None:
        self._shutdown.set()

    # ------------------------------------------------------------------
    # Poll loop
    # ------------------------------------------------------------------
    async def _poll_loop(self, consumer: Consumer) -> None:
        loop = asyncio.get_running_loop()
        poll_timeout = settings.poll_timeout_ms / 1000.0

        while not self._shutdown.is_set():
            msg: Message | None = await loop.run_in_executor(
                self._consumer_executor,
                consumer.poll,
                poll_timeout,
            )

            if msg is None:
                continue
            if msg.error():
                err = msg.error()
                if err.code() == KafkaError._PARTITION_EOF:
                    continue
                logger.error("Kafka error: {}", err)
                continue

            event = _parse_message(msg)
            if event is None:
                continue

            # Update sliding window and detect anomalies
            alerts = self._detector.detect(event)
            self._microbatch.add(event)
            self._msg_count += 1

            # Handle alerts asynchronously
            if alerts:
                for alert in alerts:
                    self._anomaly_count += 1
                    # Publish to Kafka (non-blocking)
                    await loop.run_in_executor(
                        self._executor,
                        self._anomaly_producer.publish,
                        alert,
                    )
                    # Write to ClickHouse
                    await loop.run_in_executor(
                        self._executor,
                        self._ch_writer.write_anomaly,
                        alert,
                    )
                    # Broadcast to WebSocket subscribers
                    for q in self._alert_queues:
                        try:
                            q.put_nowait(alert)
                        except asyncio.QueueFull:
                            pass  # Drop if subscriber is slow

            # Flush on size trigger (time trigger is handled by _flush_loop)
            if self._microbatch.should_flush():
                await self._do_flush(consumer)

    # ------------------------------------------------------------------
    # Microbatch flush
    # ------------------------------------------------------------------
    async def _flush_loop(self) -> None:
        """Background task: flush on time interval."""
        interval = settings.microbatch_interval_ms / 1000.0
        while not self._shutdown.is_set():
            await asyncio.sleep(interval)
            # We don't have a consumer reference here; commit is deferred.
            events = self._microbatch.flush()
            if events:
                loop = asyncio.get_running_loop()
                try:
                    written = await loop.run_in_executor(
                        self._executor,
                        self._ch_writer.write_batch,
                        events,
                    )
                    logger.debug("Time-triggered flush: wrote {} rows", written)
                except Exception as exc:  # noqa: BLE001
                    logger.error("Flush failed: {}", exc)

    async def _do_flush(self, consumer: Consumer) -> None:
        """Flush microbatch and commit offsets after successful write."""
        events = self._microbatch.flush()
        if not events:
            return
        loop = asyncio.get_running_loop()
        try:
            written = await loop.run_in_executor(
                self._executor,
                self._ch_writer.write_batch,
                events,
            )
            # Commit offsets only after durable write
            await loop.run_in_executor(
                self._consumer_executor,
                consumer.commit,
                False,  # asynchronous=False → synchronous commit
            )
            logger.debug("Flushed {} rows and committed offsets", written)
        except Exception as exc:  # noqa: BLE001
            logger.error("Batch write or commit failed: {}", exc)

    # ------------------------------------------------------------------
    # Metrics
    # ------------------------------------------------------------------
    async def _metrics_loop(self) -> None:
        while not self._shutdown.is_set():
            await asyncio.sleep(5.0)
            now = time.monotonic()
            elapsed = now - self._metrics_ts
            if elapsed > 0:
                logger.info(
                    "Processor metrics | msgs/s={:.0f}  anomalies/s={:.2f}  vehicles={}",
                    self._msg_count / elapsed,
                    self._anomaly_count / elapsed,
                    self._window.vehicle_count(),
                )
            self._msg_count = 0
            self._anomaly_count = 0
            self._metrics_ts = now
