"""
Router: /api/v1/vehicles

Per-vehicle listing, time-range history, and aggregate stats.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query
from loguru import logger

from ..database import execute_query
from ..models import VehicleHistory, VehicleMetricPoint, VehicleStats, VehicleSummary

router = APIRouter(prefix="/api/v1/vehicles", tags=["vehicles"])


# ── / — list vehicles ─────────────────────────────────────────────────────────

_SQL_LIST_VEHICLES = """
SELECT
    vehicle_id,
    max(timestamp_utc)  AS last_seen,
    count()             AS event_count
FROM telemetry_events
GROUP BY vehicle_id
ORDER BY last_seen DESC
"""


@router.get(
    "",
    response_model=list[VehicleSummary],
    summary="List all known vehicles (no trailing slash)",
    include_in_schema=False,
)
@router.get(
    "/",
    response_model=list[VehicleSummary],
    summary="List all known vehicles",
)
async def list_vehicles() -> list[VehicleSummary]:
    """Return distinct vehicle IDs with their last-seen timestamp and total event count."""
    try:
        rows = await execute_query(_SQL_LIST_VEHICLES)
    except Exception as exc:
        logger.exception("ClickHouse error in list_vehicles")
        raise HTTPException(status_code=503, detail=f"Database error: {exc}") from exc

    return [
        VehicleSummary(
            vehicle_id=row["vehicle_id"],
            last_seen=row["last_seen"],
            event_count=int(row["event_count"]),
        )
        for row in rows
    ]


# ── /{vehicle_id}/history — time-range query ──────────────────────────────────

_SQL_HISTORY_COUNT = """
SELECT count() AS cnt
FROM telemetry_events
WHERE vehicle_id = {vehicle_id:String}
  AND timestamp_utc BETWEEN {start:DateTime} AND {end:DateTime}
"""

_SQL_HISTORY = """
SELECT
    timestamp_utc,
    speed_kmh,
    engine_temp_c,
    battery_soc_pct,
    tire_pressure_bar,
    vibration_hz,
    is_anomaly,
    anomaly_type
FROM telemetry_events
WHERE vehicle_id = {vehicle_id:String}
  AND timestamp_utc BETWEEN {start:DateTime} AND {end:DateTime}
ORDER BY timestamp_utc DESC
LIMIT {limit:UInt32}
"""

_DEFAULT_START = datetime(2000, 1, 1, tzinfo=timezone.utc)
_DEFAULT_END_FACTORY = lambda: datetime.now(timezone.utc)  # noqa: E731


@router.get(
    "/{vehicle_id}/history",
    response_model=VehicleHistory,
    summary="Time-range history for a vehicle",
)
async def get_vehicle_history(
    vehicle_id: Annotated[str, Path(description="Target vehicle identifier.")],
    start: Annotated[
        datetime | None,
        Query(description="ISO-8601 start datetime (inclusive). Defaults to epoch."),
    ] = None,
    end: Annotated[
        datetime | None,
        Query(description="ISO-8601 end datetime (inclusive). Defaults to now."),
    ] = None,
    limit: Annotated[
        int,
        Query(ge=1, le=10_000, description="Maximum number of rows to return."),
    ] = 1000,
) -> VehicleHistory:
    """Query telemetry_events for a specific vehicle within the requested time window."""
    start_dt: datetime = start or _DEFAULT_START
    end_dt: datetime = end or datetime.now(timezone.utc)

    if start_dt.tzinfo is None:
        start_dt = start_dt.replace(tzinfo=timezone.utc)
    if end_dt.tzinfo is None:
        end_dt = end_dt.replace(tzinfo=timezone.utc)

    if end_dt <= start_dt:
        raise HTTPException(status_code=422, detail="'end' must be after 'start'.")

    params: dict = {
        "vehicle_id": vehicle_id,
        "start": start_dt,
        "end": end_dt,
        "limit": limit,
    }

    try:
        count_rows = await execute_query(_SQL_HISTORY_COUNT, {k: v for k, v in params.items() if k != "limit"})
        data_rows = await execute_query(_SQL_HISTORY, params)
    except Exception as exc:
        logger.exception("ClickHouse error in get_vehicle_history vehicle_id={}", vehicle_id)
        raise HTTPException(status_code=503, detail=f"Database error: {exc}") from exc

    total_count: int = int(count_rows[0]["cnt"]) if count_rows else 0

    points = [
        VehicleMetricPoint(
            timestamp_utc=row["timestamp_utc"],
            speed_kmh=float(row["speed_kmh"]),
            engine_temp_c=float(row["engine_temp_c"]),
            battery_soc_pct=float(row["battery_soc_pct"]),
            tire_pressure_bar=float(row["tire_pressure_bar"]),
            vibration_hz=float(row["vibration_hz"]),
            is_anomaly=bool(row["is_anomaly"]),
            anomaly_type=row.get("anomaly_type") or "",
        )
        for row in data_rows
    ]

    return VehicleHistory(vehicle_id=vehicle_id, points=points, total_count=total_count)


# ── /{vehicle_id}/stats — aggregate stats ─────────────────────────────────────

_SQL_VEHICLE_STATS = """
SELECT
    avg(avg_speed_kmh)                                       AS avg_speed,
    max(max_engine_temp_c)                                   AS max_temp,
    min(min_battery_soc_pct)                                 AS min_battery,
    if(sum(event_count) > 0, sum(anomaly_count) / sum(event_count), 0.0) AS anomaly_ratio
FROM v_vehicle_metrics_minute
WHERE vehicle_id = {vehicle_id:String}
"""


@router.get(
    "/{vehicle_id}/stats",
    response_model=VehicleStats,
    summary="Aggregate stats for a vehicle",
)
async def get_vehicle_stats(
    vehicle_id: Annotated[str, Path(description="Target vehicle identifier.")],
) -> VehicleStats:
    """
    Return lifetime aggregate statistics for *vehicle_id* sourced from
    the vehicle_metrics_minute materialized view.
    """
    try:
        rows = await execute_query(_SQL_VEHICLE_STATS, {"vehicle_id": vehicle_id})
    except Exception as exc:
        logger.exception("ClickHouse error in get_vehicle_stats vehicle_id={}", vehicle_id)
        raise HTTPException(status_code=503, detail=f"Database error: {exc}") from exc

    if not rows or rows[0].get("avg_speed") is None:
        raise HTTPException(status_code=404, detail=f"No stats found for vehicle '{vehicle_id}'.")

    row = rows[0]
    return VehicleStats(
        vehicle_id=vehicle_id,
        avg_speed_kmh=round(float(row["avg_speed"]), 3),
        max_engine_temp_c=round(float(row["max_temp"]), 3),
        min_battery_soc_pct=round(float(row["min_battery"]), 3),
        anomaly_ratio=round(float(row["anomaly_ratio"]), 6),
    )
