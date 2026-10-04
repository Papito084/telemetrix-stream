"""
Telemetrix Gateway — FastAPI application entry point.

Start-up sequence (lifespan):
  1. Initialise ClickHouse client (eager warm-up).
  2. Launch throughput-broadcaster asyncio task.
  3. Start Kafka consumer in a daemon thread.

Shutdown sequence:
  4. Signal Kafka consumer to stop.
  5. Cancel throughput-broadcaster task.
  6. Close ClickHouse client.
"""

from __future__ import annotations

import asyncio
import json
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from confluent_kafka import Consumer, KafkaError, KafkaException
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from .config import settings
from .database import close_client, get_client
from .routers import metrics, vehicles
from .routers.websocket import broadcast_anomaly, manager, router as ws_router
from .routers.websocket import throughput_broadcaster

# ── Kafka consumer ─────────────────────────────────────────────────────────────

_kafka_stop_event = threading.Event()


def _build_kafka_consumer() -> Consumer:
    return Consumer(
        {
            "bootstrap.servers": settings.redpanda_brokers,
            "group.id": "telemetrix-gateway",
            "auto.offset.reset": "latest",
            "enable.auto.commit": True,
            "session.timeout.ms": 10_000,
            "max.poll.interval.ms": 30_000,
        }
    )


def _kafka_consumer_thread(loop: asyncio.AbstractEventLoop) -> None:
    """
    Long-running daemon thread: polls the anomalies Kafka topic and
    schedules ``broadcast_anomaly`` on the main event loop.
    """
    consumer: Consumer | None = None
    try:
        consumer = _build_kafka_consumer()
        consumer.subscribe([settings.topic_anomalies])
        logger.info("Kafka consumer subscribed to '{}'", settings.topic_anomalies)

        while not _kafka_stop_event.is_set():
            msg = consumer.poll(timeout=1.0)
            if msg is None:
                continue
            if msg.error():
                if msg.error().code() == KafkaError._PARTITION_EOF:  # noqa: SLF001
                    continue
                raise KafkaException(msg.error())

            try:
                payload: dict = json.loads(msg.value().decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                logger.warning("Skipping malformed Kafka message: {}", exc)
                continue

            # Bridge sync thread → async event loop.
            asyncio.run_coroutine_threadsafe(broadcast_anomaly(payload), loop)

    except Exception as exc:  # noqa: BLE001
        logger.exception("Kafka consumer thread crashed: {}", exc)
    finally:
        if consumer is not None:
            consumer.close()
        logger.info("Kafka consumer thread exited.")


# ── Lifespan ───────────────────────────────────────────────────────────────────


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage startup and graceful shutdown of background services."""
    # 1. Warm up ClickHouse connection.
    try:
        get_client()
        logger.info("ClickHouse connection established.")
    except Exception as exc:  # noqa: BLE001
        logger.error("Could not connect to ClickHouse at startup: {}", exc)

    # 2. Start the throughput broadcaster coroutine.
    broadcaster_task = asyncio.create_task(throughput_broadcaster(), name="throughput-broadcaster")
    logger.info("Throughput broadcaster task started.")

    # 3. Start the Kafka consumer daemon thread.
    _kafka_stop_event.clear()
    loop = asyncio.get_running_loop()
    kafka_thread = threading.Thread(
        target=_kafka_consumer_thread,
        args=(loop,),
        daemon=True,
        name="kafka-consumer",
    )
    kafka_thread.start()
    logger.info("Kafka consumer thread started.")

    yield  # ← application is running

    # 4. Stop Kafka consumer thread.
    logger.info("Shutting down Kafka consumer thread…")
    _kafka_stop_event.set()
    kafka_thread.join(timeout=10)

    # 5. Cancel broadcaster task.
    broadcaster_task.cancel()
    try:
        await broadcaster_task
    except asyncio.CancelledError:
        pass
    logger.info("Throughput broadcaster task stopped.")

    # 6. Close ClickHouse client.
    close_client()

    logger.info("Gateway shutdown complete.")


# ── Application factory ────────────────────────────────────────────────────────


def create_app() -> FastAPI:
    application = FastAPI(
        title="Telemetrix Gateway",
        description=(
            "Real-time vehicle telemetry stream-processing API. "
            "Provides fleet KPIs, per-vehicle history, anomaly feeds, "
            "and a live WebSocket stream."
        ),
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # ── CORS ──────────────────────────────────────────────────────────────────
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Routers ───────────────────────────────────────────────────────────────
    application.include_router(metrics.router)
    application.include_router(vehicles.router)
    application.include_router(ws_router)

    # ── Health check ──────────────────────────────────────────────────────────
    @application.get(
        "/health",
        tags=["ops"],
        summary="Liveness / readiness probe",
        response_model=dict,
    )
    async def health_check() -> dict:
        """
        Returns ``{"status": "ok"}`` when the service is alive.
        Also reports the number of active WebSocket clients.
        """
        return {
            "status": "ok",
            "ws_clients": manager.count,
        }

    return application


app = create_app()
