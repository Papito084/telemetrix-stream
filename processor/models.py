"""
Pydantic v2 domain models for the Telemetrix processor.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


# ---------------------------------------------------------------------------
# Inbound event
# ---------------------------------------------------------------------------
class TelemetryEvent(BaseModel):
    """Mirrors the producer's TelemetryEvent dataclass. Validated on ingest."""

    model_config = {"frozen": True}

    event_id: str
    vehicle_id: str
    timestamp_utc: str  # ISO8601 with milliseconds, e.g. "2024-01-15T12:00:00.123Z"
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    speed_kmh: float = Field(ge=0.0)
    engine_temp_c: float
    battery_soc_pct: float = Field(ge=0.0, le=100.0)
    tire_pressure_bar: float = Field(gt=0.0)
    vibration_hz: float = Field(ge=0.0)
    is_anomaly: bool
    anomaly_type: str

    @field_validator("speed_kmh")
    @classmethod
    def _validate_speed(cls, v: float) -> float:
        if v > 500.0:
            raise ValueError(f"Unrealistic speed value: {v}")
        return v


# ---------------------------------------------------------------------------
# Anomaly alert (outbound)
# ---------------------------------------------------------------------------
ThresholdType = Literal["zscore", "absolute"]
Severity = Literal["WARNING", "CRITICAL"]


class AnomalyAlert(BaseModel):
    """Emitted by the AnomalyDetector and published to the anomalies topic."""

    vehicle_id: str
    event_id: str
    timestamp_utc: str
    metric_name: str
    current_value: float
    mean_value: float
    std_value: float
    z_score: float
    threshold_type: ThresholdType
    severity: Severity

    def to_clickhouse_row(self) -> dict[str, object]:
        """Return a flat dict suitable for ClickHouse parameter substitution."""
        return {
            "vehicle_id": self.vehicle_id,
            "event_id": self.event_id,
            "timestamp_utc": self.timestamp_utc,
            "metric_name": self.metric_name,
            "current_value": self.current_value,
            "mean_value": self.mean_value,
            "std_value": self.std_value,
            "z_score": self.z_score,
            "threshold_type": self.threshold_type,
            "severity": self.severity,
        }
