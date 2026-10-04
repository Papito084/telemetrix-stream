"""
Kafka producer wrapper that publishes AnomalyAlert events to the anomalies topic.
"""
from __future__ import annotations

import orjson
from confluent_kafka import Producer, KafkaException  # type: ignore[import-untyped]
from loguru import logger

from processor.config import settings
from processor.models import AnomalyAlert


def _delivery_report(err: Exception | None, msg: object) -> None:
    if err:
        logger.warning("Anomaly delivery failed: {}", err)
    else:
        logger.debug("Anomaly delivered to {}", getattr(msg, "topic", "?"))


class AnomalyProducer:
    """
    Thin confluent-kafka wrapper that serialises :class:`~processor.models.AnomalyAlert`
    objects as JSON and produces them to the configured anomalies topic.

    Intended to be called from within the async consumer's executor thread, or
    directly from synchronous code.  The underlying ``Producer`` is *not*
    thread-safe; callers must ensure single-threaded access or use one instance
    per thread.
    """

    def __init__(self) -> None:
        self._topic = settings.topic_anomalies
        self._producer = Producer(
            {
                "bootstrap.servers": settings.redpanda_brokers,
                "linger.ms": 2,
                "acks": "1",
                "compression.type": "lz4",
            }
        )

    def publish(self, alert: AnomalyAlert) -> None:
        """
        Serialise and produce *alert*.  Non-blocking; delivery is confirmed
        asynchronously via :func:`_delivery_report`.
        """
        payload = orjson.dumps(alert.model_dump())
        try:
            self._producer.produce(
                self._topic,
                key=alert.vehicle_id.encode(),
                value=payload,
                on_delivery=_delivery_report,
            )
            self._producer.poll(0)
        except KafkaException as exc:
            logger.error("Failed to produce anomaly alert: {}", exc)

    def flush(self, timeout: float = 10.0) -> None:
        """Block until all outstanding messages are delivered."""
        self._producer.flush(timeout=timeout)

    def close(self) -> None:
        """Flush and release producer resources."""
        self.flush()
