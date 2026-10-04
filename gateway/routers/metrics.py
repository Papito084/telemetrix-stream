"""
Router: /api/v1/metrics

Endpoints that surface aggregated fleet-level KPIs and time-series throughput
data from ClickHouse materialized views.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from loguru import logger

from ..database import execute_query
from ..models import AnomalyEvent, FleetThroughput, MetricsOverview

router = APIRouter(prefix="/api/v1/metrics", tags=["metrics"])


# ── /overview ─────────────────────────────────────────────────────────────────

_SQL_TOTAL_EVENTS = "SELECT count() AS cnt FROM telemetry_events"

_SQL_EVENTS_LAST_HOUR = """
SELECT count() AS cnt
FROM telemetry_events
WHERE timestamp_utc >= now() - INTERVAL 1 HOUR
"""

_SQL_ANOMALIES_LAST_HOUR = """
SELECT count() AS cnt
FROM telemetry_events
WHERE is_anomaly = 1
  AND timestamp_utc >= now() - INTERVAL 1 HOUR
"""

_SQL_AVG_THROUGHPUT = """
SELECT avg(events_count) AS avg_eps
FROM v_fleet_throughput
WHERE second_bucket >= now() - INTERVAL 10 MINUTE
"""

_SQL_ACTIVE_VEHICLES = """
SELECT uniqExact(vehicle_id) AS cnt
FROM telemetry_events
WHERE timestamp_utc >= now() - INTERVAL 5 MINUTE
"""

_SQL_LATENCY_PERCENTILES = """
SELECT
    quantile(0.50)(processing_latency_ms) AS p50,
    quantile(0.99)(processing_latency_ms) AS p99
FROM telemetry_events
WHERE timestamp_utc >= now() - INTERVAL 1 HOUR
"""


@router.get(
    "/overview",
    response_model=MetricsOverview,
    summary="Fleet-level metrics overview",
)
async def get_overview() -> MetricsOverview:
    """Return high-level KPIs for the entire fleet."""
    try:
        total_rows = await execute_query(_SQL_TOTAL_EVENTS)
        hour_rows = await execute_query(_SQL_EVENTS_LAST_HOUR)
        anomaly_rows = await execute_query(_SQL_ANOMALIES_LAST_HOUR)
        throughput_rows = await execute_query(_SQL_AVG_THROUGHPUT)
        vehicle_rows = await execute_query(_SQL_ACTIVE_VEHICLES)
        latency_rows = await execute_query(_SQL_LATENCY_PERCENTILES)
    except Exception as exc:
        logger.exception("ClickHouse error in /overview")
        raise HTTPException(status_code=503, detail=f"Database error: {exc}") from exc

    total_events: int = int(total_rows[0]["cnt"]) if total_rows else 0
    events_last_hour: int = int(hour_rows[0]["cnt"]) if hour_rows else 0
    anomalies_last_hour: int = int(anomaly_rows[0]["cnt"]) if anomaly_rows else 0
    avg_throughput: float = float(throughput_rows[0]["avg_eps"]) if throughput_rows and throughput_rows[0]["avg_eps"] is not None else 0.0
    active_vehicles: int = int(vehicle_rows[0]["cnt"]) if vehicle_rows else 0

    p50: float = 0.0
    p99: float = 0.0
    if latency_rows:
        row = latency_rows[0]
        p50 = float(row["p50"]) if row.get("p50") is not None else 0.0
        p99 = float(row["p99"]) if row.get("p99") is not None else 0.0

    return MetricsOverview(
        total_events=total_events,
        events_last_hour=events_last_hour,
        anomalies_last_hour=anomalies_last_hour,
        avg_throughput_per_second=round(avg_throughput, 4),
        active_vehicles=active_vehicles,
        p50_latency_ms=round(p50, 3),
        p99_latency_ms=round(p99, 3),
    )


# ── /throughput ───────────────────────────────────────────────────────────────

_SQL_THROUGHPUT_SERIES = """
SELECT
    second_bucket AS timestamp_utc,
    events_count AS events_per_second,
    anomaly_count
FROM v_fleet_throughput
WHERE second_bucket >= now() - INTERVAL {minutes:UInt32} MINUTE
ORDER BY second_bucket ASC
"""


@router.get(
    "/throughput",
    response_model=list[FleetThroughput],
    summary="Events-per-second time series",
)
async def get_throughput(
    minutes: Annotated[int, Query(ge=1, le=1440, description="Look-back window in minutes.")] = 5,
) -> list[FleetThroughput]:
    """Return per-second throughput buckets from the fleet_throughput materialized view."""
    try:
        rows = await execute_query(_SQL_THROUGHPUT_SERIES, {"minutes": minutes})
    except Exception as exc:
        logger.exception("ClickHouse error in /throughput")
        raise HTTPException(status_code=503, detail=f"Database error: {exc}") from exc

    return [
        FleetThroughput(
            timestamp_utc=row["timestamp_utc"],
            events_per_second=int(row["events_per_second"]),
            anomaly_count=int(row["anomaly_count"]),
        )
        for row in rows
    ]


# ── /anomalies ────────────────────────────────────────────────────────────────

_SQL_RECENT_ANOMALIES = """
SELECT
    vehicle_id,
    timestamp_utc,
    metric_name,
    current_value,
    z_score,
    severity,
    threshold_type AS anomaly_type
FROM anomaly_alerts
WHERE 1 = 1
  /*severity_filter*/
ORDER BY timestamp_utc DESC
LIMIT {limit:UInt32}
"""


@router.get(
    "/anomalies",
    response_model=list[AnomalyEvent],
    summary="Recent anomaly events",
)
async def get_anomalies(
    limit: Annotated[int, Query(ge=1, le=1000, description="Maximum rows to return.")] = 50,
    severity: Annotated[str, Query(description="Filter by severity: low|medium|high|critical. Empty = all.")] = "",
) -> list[AnomalyEvent]:
    """Return the most recent anomaly events, optionally filtered by severity."""
    severity_filter = ""
    params: dict = {"limit": limit}
    if severity:
        sev_clean = severity.strip().upper()
        allowed = {"WARNING", "CRITICAL", "LOW", "MEDIUM", "HIGH"}
        if sev_clean not in allowed:
            raise HTTPException(
                status_code=422,
                detail=f"severity must be one of {sorted(allowed)}",
            )
        severity_filter = "AND upper(severity) = {severity:String}"
        params["severity"] = sev_clean

    sql = _SQL_RECENT_ANOMALIES.replace("/*severity_filter*/", severity_filter)
    try:
        rows = await execute_query(sql, params)
    except Exception as exc:
        logger.exception("ClickHouse error in /anomalies")
        raise HTTPException(status_code=503, detail=f"Database error: {exc}") from exc

    return [
        AnomalyEvent(
            vehicle_id=row["vehicle_id"],
            timestamp_utc=row["timestamp_utc"],
            metric_name=row.get("metric_name", ""),
            current_value=float(row.get("current_value", 0.0)),
            z_score=float(row["z_score"]) if row.get("z_score") is not None else None,
            severity=row.get("severity", "low"),
            anomaly_type=row.get("anomaly_type", ""),
        )
        for row in rows
    ]
