"""
Anomaly detector using Z-Score analysis over sliding windows with absolute
threshold fallback when insufficient samples are available.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass

from processor.config import settings
from processor.models import AnomalyAlert, Severity, TelemetryEvent
from processor.sliding_window import SlidingWindowBuffer, WindowStats

# ---------------------------------------------------------------------------
# Metric specifications
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class _MetricSpec:
    """Defines per-metric absolute thresholds and severity classification."""

    field: str
    absolute_threshold: float
    above: bool           # True → flag when value > threshold; False → value < threshold
    warning_z: float      # |z| >= warning_z → WARNING
    critical_z: float     # |z| >= critical_z → CRITICAL


_METRICS: tuple[_MetricSpec, ...] = (
    _MetricSpec("speed_kmh",          150.0, above=True,  warning_z=2.5, critical_z=3.5),
    _MetricSpec("engine_temp_c",      115.0, above=True,  warning_z=2.5, critical_z=3.5),
    _MetricSpec("battery_soc_pct",     10.0, above=False, warning_z=2.5, critical_z=3.5),
    _MetricSpec("tire_pressure_bar",    1.8, above=False, warning_z=2.5, critical_z=3.5),
    _MetricSpec("vibration_hz",        75.0, above=True,  warning_z=2.5, critical_z=3.5),
)

_MIN_SAMPLES_FOR_ZSCORE: int = 5


class AnomalyDetector:
    """
    Stateless detector that delegates history storage to a
    :class:`~processor.sliding_window.SlidingWindowBuffer`.

    Parameters
    ----------
    window:
        Shared sliding-window buffer (injected dependency).
    zscore_threshold:
        Minimum |z| to flag an anomaly via Z-Score.  Defaults to the
        value from :data:`~processor.config.settings`.
    window_seconds:
        How far back the window extends when computing statistics.
    """

    def __init__(
        self,
        window: SlidingWindowBuffer,
        zscore_threshold: float | None = None,
        window_seconds: int | None = None,
    ) -> None:
        self._window = window
        self._zscore_threshold = zscore_threshold if zscore_threshold is not None else settings.zscore_threshold
        self._window_seconds = window_seconds if window_seconds is not None else settings.sliding_window_seconds

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def detect(self, event: TelemetryEvent) -> list[AnomalyAlert]:
        """
        Update the sliding window with values from *event* then detect
        anomalies across all monitored metrics.

        Returns a (possibly empty) list of :class:`~processor.models.AnomalyAlert`.
        """
        now = time.monotonic()
        event_values: dict[str, float] = {
            "speed_kmh":          event.speed_kmh,
            "engine_temp_c":      event.engine_temp_c,
            "battery_soc_pct":    event.battery_soc_pct,
            "tire_pressure_bar":  event.tire_pressure_bar,
            "vibration_hz":       event.vibration_hz,
        }

        # Feed values into the window buffer before computing stats so the
        # current observation is included in the next call's history.
        for field, value in event_values.items():
            self._window.add_event(event.vehicle_id, field, value, now)

        alerts: list[AnomalyAlert] = []

        for spec in _METRICS:
            value = event_values[spec.field]
            stats = self._window.get_window_stats(
                event.vehicle_id, spec.field, float(self._window_seconds)
            )
            alert = self._evaluate(event, spec, value, stats)
            if alert is not None:
                alerts.append(alert)

        return alerts

    # ------------------------------------------------------------------
    # Internal evaluation helpers
    # ------------------------------------------------------------------
    def _evaluate(
        self,
        event: TelemetryEvent,
        spec: _MetricSpec,
        value: float,
        stats: WindowStats,
    ) -> AnomalyAlert | None:
        """Return an alert if *value* breaches a threshold, else ``None``."""

        if stats.count >= _MIN_SAMPLES_FOR_ZSCORE and stats.std > 0.0:
            return self._zscore_eval(event, spec, value, stats)
        else:
            return self._absolute_eval(event, spec, value, stats)

    def _zscore_eval(
        self,
        event: TelemetryEvent,
        spec: _MetricSpec,
        value: float,
        stats: WindowStats,
    ) -> AnomalyAlert | None:
        z = (value - stats.mean) / stats.std
        abs_z = abs(z)
        if abs_z < self._zscore_threshold:
            return None
        severity: Severity = "CRITICAL" if abs_z >= spec.critical_z else "WARNING"
        return AnomalyAlert(
            vehicle_id=event.vehicle_id,
            event_id=event.event_id,
            timestamp_utc=event.timestamp_utc,
            metric_name=spec.field,
            current_value=value,
            mean_value=stats.mean,
            std_value=stats.std,
            z_score=round(z, 4),
            threshold_type="zscore",
            severity=severity,
        )

    @staticmethod
    def _absolute_eval(
        event: TelemetryEvent,
        spec: _MetricSpec,
        value: float,
        stats: WindowStats,
    ) -> AnomalyAlert | None:
        breached = (value > spec.absolute_threshold) if spec.above else (value < spec.absolute_threshold)
        if not breached:
            return None

        # For absolute alerts, z_score and stats are synthetic since we lack history.
        z_synthetic = math.nan
        return AnomalyAlert(
            vehicle_id=event.vehicle_id,
            event_id=event.event_id,
            timestamp_utc=event.timestamp_utc,
            metric_name=spec.field,
            current_value=value,
            mean_value=stats.mean,
            std_value=stats.std,
            z_score=z_synthetic,
            threshold_type="absolute",
            severity="CRITICAL",
        )
