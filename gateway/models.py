"""
Pydantic v2 response models for the Telemetrix gateway.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class MetricsOverview(BaseModel):
    """High-level fleet KPIs returned by GET /api/v1/metrics/overview."""

    model_config = ConfigDict(populate_by_name=True)

    total_events: int = Field(..., description="Total telemetry events stored.")
    events_last_hour: int = Field(..., description="Events recorded in the past 60 minutes.")
    anomalies_last_hour: int = Field(..., description="Anomalous events in the past 60 minutes.")
    avg_throughput_per_second: float = Field(..., description="Average events/sec from the fleet_throughput MV.")
    active_vehicles: int = Field(..., description="Distinct vehicle_ids seen in the last 5 minutes.")
    p50_latency_ms: float = Field(..., description="Median processing latency in milliseconds.")
    p99_latency_ms: float = Field(..., description="99th-percentile processing latency in milliseconds.")


class VehicleMetricPoint(BaseModel):
    """Single telemetry snapshot for a vehicle at a given timestamp."""

    model_config = ConfigDict(populate_by_name=True)

    timestamp_utc: datetime
    speed_kmh: float
    engine_temp_c: float
    battery_soc_pct: float
    tire_pressure_bar: float
    vibration_hz: float
    is_anomaly: bool
    anomaly_type: str


class VehicleHistory(BaseModel):
    """Paginated time-series history for a single vehicle."""

    model_config = ConfigDict(populate_by_name=True)

    vehicle_id: str
    points: list[VehicleMetricPoint]
    total_count: int = Field(..., description="Total number of matching rows (before LIMIT).")


class AnomalyEvent(BaseModel):
    """A single detected anomaly event."""

    model_config = ConfigDict(populate_by_name=True)

    vehicle_id: str
    timestamp_utc: datetime
    metric_name: str
    current_value: float
    z_score: float | None = None
    severity: str = Field(..., description="low | medium | high | critical")
    anomaly_type: str


class FleetThroughput(BaseModel):
    """One-second aggregated fleet throughput bucket."""

    model_config = ConfigDict(populate_by_name=True)

    timestamp_utc: datetime
    events_per_second: int
    anomaly_count: int


class VehicleSummary(BaseModel):
    """Brief vehicle summary returned by GET /api/v1/vehicles/."""

    model_config = ConfigDict(populate_by_name=True)

    vehicle_id: str
    last_seen: datetime
    event_count: int


class VehicleStats(BaseModel):
    """Aggregated stats for a vehicle from the vehicle_metrics_minute MV."""

    model_config = ConfigDict(populate_by_name=True)

    vehicle_id: str
    avg_speed_kmh: float
    max_engine_temp_c: float
    min_battery_soc_pct: float
    anomaly_ratio: float = Field(..., description="Fraction of events flagged as anomalies (0.0–1.0).")
