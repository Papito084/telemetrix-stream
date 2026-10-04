"""
Tests for AnomalyDetector.

Covers: Z-Score detection after warm-up, absolute threshold fallback, absence
of false positives on normal data, and simultaneous multi-metric anomalies.
"""
from __future__ import annotations

import math
import time

import pytest

from processor.anomaly_detector import AnomalyDetector, _MIN_SAMPLES_FOR_ZSCORE
from processor.models import TelemetryEvent
from processor.sliding_window import SlidingWindowBuffer


# ---------------------------------------------------------------------------
# Shared fixture helpers
# ---------------------------------------------------------------------------
def _make_event(
    vehicle_id: str = "VH-TEST",
    speed: float = 60.0,
    temp: float = 85.0,
    battery: float = 70.0,
    pressure: float = 2.5,
    vibration: float = 20.0,
    is_anomaly: bool = False,
    anomaly_type: str = "",
) -> TelemetryEvent:
    return TelemetryEvent(
        event_id="evt-0001",
        vehicle_id=vehicle_id,
        timestamp_utc="2024-01-01T00:00:00.000Z",
        latitude=-33.865,
        longitude=151.209,
        speed_kmh=speed,
        engine_temp_c=temp,
        battery_soc_pct=battery,
        tire_pressure_bar=pressure,
        vibration_hz=vibration,
        is_anomaly=is_anomaly,
        anomaly_type=anomaly_type,
    )


def _detector_with_window(zscore_threshold: float = 3.0, window_seconds: int = 60) -> tuple[AnomalyDetector, SlidingWindowBuffer]:
    window = SlidingWindowBuffer()
    detector = AnomalyDetector(window, zscore_threshold=zscore_threshold, window_seconds=window_seconds)
    return detector, window


# ---------------------------------------------------------------------------
# test_zscore_detection
# ---------------------------------------------------------------------------
def test_zscore_detection() -> None:
    """
    After injecting 20 tightly clustered normal speed values, an extreme speed
    event should be flagged via Z-Score.
    """
    detector, _ = _detector_with_window(zscore_threshold=3.0)

    # Warm up: 20 events with speed ~60 km/h (very small variance)
    for _ in range(20):
        alerts = detector.detect(_make_event(vehicle_id="VH-ZS", speed=60.0 + 0.1))
        # Warming up — we may get absolute alerts on other metrics but not speed
        # as speed=60 is well below the absolute threshold of 150.

    # Now inject an extreme speed
    extreme = _make_event(vehicle_id="VH-ZS", speed=250.0)
    alerts = detector.detect(extreme)

    speed_alerts = [a for a in alerts if a.metric_name == "speed_kmh"]
    assert len(speed_alerts) >= 1, "Expected at least one speed anomaly alert"
    alert = speed_alerts[0]
    assert alert.threshold_type == "zscore"
    assert abs(alert.z_score) > 3.0
    assert alert.severity in ("WARNING", "CRITICAL")


# ---------------------------------------------------------------------------
# test_absolute_threshold_fallback
# ---------------------------------------------------------------------------
def test_absolute_threshold_fallback() -> None:
    """With fewer than 5 samples, absolute thresholds should trigger."""
    detector, _ = _detector_with_window()

    # Only 2 events before the anomaly — not enough for Z-Score
    for _ in range(2):
        detector.detect(_make_event(vehicle_id="VH-ABS", speed=60.0))

    # Inject an over-speed
    alerts = detector.detect(_make_event(vehicle_id="VH-ABS", speed=160.0))
    speed_alerts = [a for a in alerts if a.metric_name == "speed_kmh"]

    assert len(speed_alerts) >= 1, "Expected absolute threshold alert"
    assert speed_alerts[0].threshold_type == "absolute"
    assert speed_alerts[0].severity == "CRITICAL"


# ---------------------------------------------------------------------------
# test_no_false_positives
# ---------------------------------------------------------------------------
def test_no_false_positives() -> None:
    """
    100 events with all metrics firmly within normal ranges must produce zero
    speed anomaly alerts (other metrics may trigger during warm-up if values
    happen to be close to absolute thresholds, so we only assert on speed here).
    """
    detector, _ = _detector_with_window(zscore_threshold=3.0)

    total_speed_alerts = 0
    for i in range(100):
        # Speed firmly in normal range: 55–65 km/h
        evt = _make_event(
            vehicle_id="VH-FP",
            speed=60.0 + (i % 5),        # cycles 60–64
            temp=85.0,
            battery=75.0,
            pressure=2.5,
            vibration=20.0,
        )
        alerts = detector.detect(evt)
        total_speed_alerts += sum(1 for a in alerts if a.metric_name == "speed_kmh")

    assert total_speed_alerts == 0, f"False positives detected: {total_speed_alerts} speed alerts"


# ---------------------------------------------------------------------------
# test_multiple_metrics
# ---------------------------------------------------------------------------
def test_multiple_metrics_simultaneous_anomaly() -> None:
    """
    An event with simultaneous over-speed AND over-temp should produce
    alerts for both metrics.
    """
    detector, _ = _detector_with_window()

    # Warm up all metrics normally for 20 events
    for _ in range(20):
        detector.detect(_make_event(vehicle_id="VH-MULTI", speed=60.0, temp=85.0))

    # Inject combined anomaly
    multi_evt = _make_event(
        vehicle_id="VH-MULTI",
        speed=220.0,   # extreme speed
        temp=140.0,    # extreme temp
    )
    alerts = detector.detect(multi_evt)

    metric_names = {a.metric_name for a in alerts}
    assert "speed_kmh" in metric_names, "Expected speed anomaly"
    assert "engine_temp_c" in metric_names, "Expected engine_temp anomaly"
