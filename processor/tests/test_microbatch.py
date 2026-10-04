"""
Tests for MicrobatchBuffer.

Covers: size-triggered flush, time-triggered flush, atomic drain-and-clear,
and concurrent thread-safe adds.
"""
from __future__ import annotations

import threading
import time

import pytest

from processor.microbatch import MicrobatchBuffer
from processor.models import TelemetryEvent


# ---------------------------------------------------------------------------
# Shared fixture
# ---------------------------------------------------------------------------
def _make_event(vehicle_id: str = "VH-001", speed: float = 60.0) -> TelemetryEvent:
    return TelemetryEvent(
        event_id="evt-1",
        vehicle_id=vehicle_id,
        timestamp_utc="2024-01-01T00:00:00.000Z",
        latitude=-33.865,
        longitude=151.209,
        speed_kmh=speed,
        engine_temp_c=85.0,
        battery_soc_pct=70.0,
        tire_pressure_bar=2.5,
        vibration_hz=20.0,
        is_anomaly=False,
        anomaly_type="",
    )


# ---------------------------------------------------------------------------
# test_flush_on_size
# ---------------------------------------------------------------------------
def test_flush_on_size() -> None:
    """should_flush() returns True once microbatch_size events are buffered."""
    batch_size = 10
    buf = MicrobatchBuffer(microbatch_size=batch_size, microbatch_interval_ms=60_000)

    for i in range(batch_size - 1):
        buf.add(_make_event(vehicle_id=f"VH-{i:03d}"))
        assert not buf.should_flush(), f"Premature flush signal at {i + 1} events"

    buf.add(_make_event(vehicle_id="VH-LAST"))
    assert buf.should_flush(), "should_flush() must be True at microbatch_size"


# ---------------------------------------------------------------------------
# test_flush_on_time
# ---------------------------------------------------------------------------
def test_flush_on_time() -> None:
    """should_flush() returns True after microbatch_interval_ms have elapsed."""
    # Use a very short interval for the test (50 ms)
    buf = MicrobatchBuffer(microbatch_size=10_000, microbatch_interval_ms=50)

    # Add one event so the buffer is non-empty
    buf.add(_make_event())
    assert not buf.should_flush(), "Flush signal must not fire immediately"

    # Wait a bit longer than the interval
    time.sleep(0.1)  # 100 ms > 50 ms threshold
    assert buf.should_flush(), "should_flush() must be True after interval elapsed"


# ---------------------------------------------------------------------------
# test_atomic_flush
# ---------------------------------------------------------------------------
def test_atomic_flush() -> None:
    """flush() returns all buffered events and leaves the buffer empty."""
    buf = MicrobatchBuffer(microbatch_size=1000, microbatch_interval_ms=60_000)
    n = 25

    for i in range(n):
        buf.add(_make_event(vehicle_id=f"VH-{i:03d}"))

    assert buf.size() == n

    events = buf.flush()

    assert len(events) == n, "flush() must return exactly n events"
    assert buf.size() == 0, "Buffer must be empty after flush()"
    assert not buf.should_flush(), "should_flush() must reset after flush()"


# ---------------------------------------------------------------------------
# test_thread_safe_add
# ---------------------------------------------------------------------------
def test_thread_safe_add() -> None:
    """Concurrent adds from multiple threads must not lose any event."""
    n_threads = 10
    events_per_thread = 300
    buf = MicrobatchBuffer(
        microbatch_size=n_threads * events_per_thread + 1,  # prevent auto-flush
        microbatch_interval_ms=60_000,
    )
    errors: list[Exception] = []

    def _worker(thread_idx: int) -> None:
        try:
            for i in range(events_per_thread):
                buf.add(_make_event(vehicle_id=f"VH-T{thread_idx:02d}-{i:04d}"))
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=_worker, args=(t,)) for t in range(n_threads)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()

    assert not errors, f"Thread errors: {errors}"
    assert buf.size() == n_threads * events_per_thread, (
        f"Expected {n_threads * events_per_thread} events, got {buf.size()}"
    )
