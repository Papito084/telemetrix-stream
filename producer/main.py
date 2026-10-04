"""
Telemetrix Producer — async vehicle telemetry event generator.

Reads configuration from environment variables and drives a confluent-kafka
producer at a configurable events-per-second rate, with periodic stress spikes
and stochastically injected anomalies.
"""
from __future__ import annotations

import asyncio
import os
import random
import signal
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Final

import orjson
from confluent_kafka import Producer, KafkaException  # type: ignore[import-untyped]
from loguru import logger

# ---------------------------------------------------------------------------
# Environment configuration
# ---------------------------------------------------------------------------
REDPANDA_BROKERS: Final[str] = os.environ.get("REDPANDA_BROKERS", "localhost:9092")
TOPIC_RAW: Final[str] = os.environ.get("TOPIC_RAW", "telemetry.raw")
EVENTS_PER_SECOND: Final[int] = int(os.environ.get("EVENTS_PER_SECOND", "2000"))
VEHICLE_COUNT: Final[int] = int(os.environ.get("VEHICLE_COUNT", "500"))
STRESS_SPIKE_INTERVAL: Final[int] = int(os.environ.get("STRESS_SPIKE_INTERVAL", "60"))
ANOMALY_RATE: Final[float] = float(os.environ.get("ANOMALY_RATE", "0.05"))
STRESS_MULTIPLIER: Final[float] = 3.0
STRESS_DURATION_S: Final[float] = 10.0
METRICS_INTERVAL_S: Final[float] = 5.0

# ---------------------------------------------------------------------------
# Anomaly type constants
# ---------------------------------------------------------------------------
ANOMALY_NONE: Final[str] = ""
ANOMALY_OVERSPEED: Final[str] = "OVERSPEED"
ANOMALY_OVERTEMP: Final[str] = "OVERTEMP"
ANOMALY_LOW_PRESSURE: Final[str] = "LOW_PRESSURE"
ANOMALY_HIGH_VIBRATION: Final[str] = "HIGH_VIBRATION"
ANOMALY_LOW_BATTERY: Final[str] = "LOW_BATTERY"


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------
@dataclass(slots=True)
class TelemetryEvent:
    """Fully typed telemetry event emitted per vehicle tick."""

    event_id: str
    vehicle_id: str
    timestamp_utc: str  # ISO8601 with ms, e.g. 2024-01-15T12:00:00.123Z
    latitude: float
    longitude: float
    speed_kmh: float
    engine_temp_c: float
    battery_soc_pct: float
    tire_pressure_bar: float
    vibration_hz: float
    is_anomaly: bool
    anomaly_type: str


# ---------------------------------------------------------------------------
# Per-vehicle state
# ---------------------------------------------------------------------------
@dataclass
class VehicleState:
    """Mutable random-walk state for a single vehicle."""

    vehicle_id: str
    latitude: float = field(default_factory=lambda: random.uniform(-33.9, -33.8))
    longitude: float = field(default_factory=lambda: random.uniform(151.0, 151.2))
    speed_kmh: float = field(default_factory=lambda: random.uniform(40.0, 80.0))
    engine_temp_c: float = field(default_factory=lambda: random.uniform(75.0, 95.0))
    battery_soc_pct: float = field(default_factory=lambda: random.uniform(40.0, 90.0))
    tire_pressure_bar: float = field(default_factory=lambda: random.uniform(2.2, 2.8))
    vibration_hz: float = field(default_factory=lambda: random.uniform(10.0, 30.0))


# ---------------------------------------------------------------------------
# Simulator
# ---------------------------------------------------------------------------
class TelemetrySimulator:
    """
    Maintains per-vehicle correlated state and emits realistic TelemetryEvent
    instances using random walks bounded by physical constraints.

    Anomalies are injected stochastically at `anomaly_rate` probability per event.
    """

    _LAT_STEP: Final[float] = 0.0005
    _LON_STEP: Final[float] = 0.0005
    _SPEED_STEP: Final[float] = 5.0
    _TEMP_STEP: Final[float] = 2.0
    _BATTERY_DRAIN: Final[float] = 0.02
    _PRESSURE_STEP: Final[float] = 0.05
    _VIB_STEP: Final[float] = 3.0

    def __init__(self, vehicle_count: int, anomaly_rate: float) -> None:
        self._anomaly_rate = anomaly_rate
        self._states: dict[str, VehicleState] = {
            f"VH-{i:05d}": VehicleState(vehicle_id=f"VH-{i:05d}")
            for i in range(vehicle_count)
        }
        self._vehicle_ids: list[str] = list(self._states.keys())

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _clamp(value: float, lo: float, hi: float) -> float:
        return max(lo, min(hi, value))

    def _step_normal(self, state: VehicleState) -> None:
        """Apply correlated random walk with physical constraints."""
        state.latitude += random.uniform(-self._LAT_STEP, self._LAT_STEP)
        state.longitude += random.uniform(-self._LON_STEP, self._LON_STEP)

        # Speed correlates with engine temp
        state.speed_kmh = self._clamp(
            state.speed_kmh + random.gauss(0, self._SPEED_STEP), 0.0, 130.0
        )
        # Higher speed → higher engine temp
        temp_drift = (state.speed_kmh - 70.0) * 0.05 + random.gauss(0, self._TEMP_STEP)
        state.engine_temp_c = self._clamp(state.engine_temp_c + temp_drift, 60.0, 110.0)

        # Battery drains slowly, can recharge occasionally (regen braking model)
        drain = self._BATTERY_DRAIN if state.speed_kmh > 10 else -0.005
        state.battery_soc_pct = self._clamp(
            state.battery_soc_pct - drain + random.gauss(0, 0.05), 10.5, 100.0
        )

        state.tire_pressure_bar = self._clamp(
            state.tire_pressure_bar + random.gauss(0, self._PRESSURE_STEP * 0.1),
            1.9,
            3.2,
        )
        state.vibration_hz = self._clamp(
            state.vibration_hz + random.gauss(0, self._VIB_STEP), 5.0, 70.0
        )

    def _inject_anomaly(self, state: VehicleState) -> tuple[float, float, float, float, float, str]:
        """
        Randomly pick one anomaly type and return overridden metric values
        along with the anomaly type string.
        """
        anomaly_choices = [
            ANOMALY_OVERSPEED,
            ANOMALY_OVERTEMP,
            ANOMALY_LOW_PRESSURE,
            ANOMALY_HIGH_VIBRATION,
            ANOMALY_LOW_BATTERY,
        ]
        chosen = random.choice(anomaly_choices)

        speed = state.speed_kmh
        temp = state.engine_temp_c
        battery = state.battery_soc_pct
        pressure = state.tire_pressure_bar
        vibration = state.vibration_hz

        if chosen == ANOMALY_OVERSPEED:
            speed = random.uniform(155.0, 200.0)
        elif chosen == ANOMALY_OVERTEMP:
            temp = random.uniform(122.0, 145.0)
        elif chosen == ANOMALY_LOW_PRESSURE:
            pressure = random.uniform(1.0, 1.79)
        elif chosen == ANOMALY_HIGH_VIBRATION:
            vibration = random.uniform(82.0, 120.0)
        elif chosen == ANOMALY_LOW_BATTERY:
            battery = random.uniform(1.0, 9.9)

        return speed, temp, battery, pressure, vibration, chosen

    def next_event(self) -> TelemetryEvent:
        """Generate the next event by round-robin sampling across vehicles."""
        vehicle_id = random.choice(self._vehicle_ids)
        state = self._states[vehicle_id]
        self._step_normal(state)

        is_anomaly = random.random() < self._anomaly_rate
        if is_anomaly:
            speed, temp, battery, pressure, vibration, anomaly_type = self._inject_anomaly(state)
        else:
            speed = state.speed_kmh
            temp = state.engine_temp_c
            battery = state.battery_soc_pct
            pressure = state.tire_pressure_bar
            vibration = state.vibration_hz
            anomaly_type = ANOMALY_NONE

        now = datetime.now(timezone.utc)
        return TelemetryEvent(
            event_id=str(uuid.uuid4()),
            vehicle_id=vehicle_id,
            timestamp_utc=now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z",
            latitude=round(state.latitude, 6),
            longitude=round(state.longitude, 6),
            speed_kmh=round(speed, 2),
            engine_temp_c=round(temp, 2),
            battery_soc_pct=round(battery, 2),
            tire_pressure_bar=round(pressure, 3),
            vibration_hz=round(vibration, 2),
            is_anomaly=is_anomaly,
            anomaly_type=anomaly_type,
        )


# ---------------------------------------------------------------------------
# Kafka delivery callback
# ---------------------------------------------------------------------------
def _delivery_callback(err: Exception | None, msg: object) -> None:
    if err:
        logger.warning("Delivery failed: {}", err)


# ---------------------------------------------------------------------------
# Async producer loop
# ---------------------------------------------------------------------------
class TelemetrixProducer:
    """
    Rate-limited async Kafka producer with stress-spike support and metrics.
    """

    def __init__(self) -> None:
        self._simulator = TelemetrySimulator(VEHICLE_COUNT, ANOMALY_RATE)
        self._producer = Producer(
            {
                "bootstrap.servers": REDPANDA_BROKERS,
                "linger.ms": 5,
                "batch.size": 131072,       # 128 KiB
                "compression.type": "lz4",
                "acks": "1",
                "queue.buffering.max.messages": 100000,
                "queue.buffering.max.kbytes": 131072,
            }
        )
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="kafka-poll")
        self._shutdown = asyncio.Event()

        # Metrics
        self._event_count: int = 0
        self._byte_count: int = 0
        self._metrics_ts: float = time.monotonic()

        # Stress-spike bookkeeping
        self._in_spike: bool = False
        self._spike_end: float = 0.0
        self._last_spike_ts: float = time.monotonic()

    # ------------------------------------------------------------------
    # Kafka I/O helpers (run in thread pool)
    # ------------------------------------------------------------------
    def _produce_sync(self, payload: bytes) -> None:
        self._producer.produce(
            TOPIC_RAW,
            value=payload,
            on_delivery=_delivery_callback,
        )
        self._producer.poll(0)

    def _flush_sync(self) -> None:
        self._producer.flush(timeout=10)

    # ------------------------------------------------------------------
    # Rate computation
    # ------------------------------------------------------------------
    def _current_rate(self) -> float:
        now = time.monotonic()
        if self._in_spike:
            if now >= self._spike_end:
                self._in_spike = False
                logger.info("Stress spike ended — returning to normal rate")
            else:
                return float(EVENTS_PER_SECOND) * STRESS_MULTIPLIER

        if now - self._last_spike_ts >= STRESS_SPIKE_INTERVAL:
            self._in_spike = True
            self._spike_end = now + STRESS_DURATION_S
            self._last_spike_ts = now
            logger.warning(
                "🔥 Stress spike started — rate x{} for {}s",
                STRESS_MULTIPLIER,
                STRESS_DURATION_S,
            )
            return float(EVENTS_PER_SECOND) * STRESS_MULTIPLIER

        return float(EVENTS_PER_SECOND)

    # ------------------------------------------------------------------
    # Metrics
    # ------------------------------------------------------------------
    def _maybe_log_metrics(self) -> None:
        now = time.monotonic()
        elapsed = now - self._metrics_ts
        if elapsed >= METRICS_INTERVAL_S:
            eps = self._event_count / elapsed
            bps = self._byte_count / elapsed
            logger.info(
                "Metrics | events/s={:.0f}  bytes/s={:.0f}  spike={}",
                eps,
                bps,
                self._in_spike,
            )
            self._event_count = 0
            self._byte_count = 0
            self._metrics_ts = now

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    async def run(self) -> None:
        loop = asyncio.get_running_loop()
        logger.info(
            "Producer starting — brokers={} topic={} rate={} vehicles={}",
            REDPANDA_BROKERS,
            TOPIC_RAW,
            EVENTS_PER_SECOND,
            VEHICLE_COUNT,
        )

        while not self._shutdown.is_set():
            rate = self._current_rate()
            interval = 1.0 / rate  # seconds per event

            # Emit one event
            event = self._simulator.next_event()
            payload = orjson.dumps(asdict(event))

            try:
                await loop.run_in_executor(self._executor, self._produce_sync, payload)
            except KafkaException as exc:
                logger.error("KafkaException: {}", exc)

            self._event_count += 1
            self._byte_count += len(payload)
            self._maybe_log_metrics()

            # Throttle to maintain target rate
            await asyncio.sleep(interval)

        # Graceful shutdown
        logger.info("Flushing remaining messages …")
        await loop.run_in_executor(self._executor, self._flush_sync)
        logger.info("Producer shut down cleanly.")

    def request_shutdown(self) -> None:
        self._shutdown.set()


# ---------------------------------------------------------------------------
# Signal handling + entry point
# ---------------------------------------------------------------------------
async def _async_main() -> None:
    producer = TelemetrixProducer()
    loop = asyncio.get_running_loop()

    def _handle_signal() -> None:
        logger.info("Shutdown signal received.")
        producer.request_shutdown()

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, _handle_signal)
        except NotImplementedError:
            # Windows does not support add_signal_handler for SIGTERM
            signal.signal(sig, lambda _s, _f: _handle_signal())

    await producer.run()


if __name__ == "__main__":
    asyncio.run(_async_main())
