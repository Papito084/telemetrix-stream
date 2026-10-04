"""
ClickHouse bulk writer using clickhouse-driver with thread-pool execution,
connection pooling, and exponential-backoff retry logic.
"""
from __future__ import annotations

from datetime import datetime, timezone
import time
from contextlib import contextmanager
from typing import Generator

from clickhouse_driver import Client  # type: ignore[import-untyped]
from loguru import logger

from processor.config import settings
from processor.models import AnomalyAlert, TelemetryEvent


def _parse_ts(ts: str | datetime) -> datetime:
    if isinstance(ts, datetime):
        return ts if ts.tzinfo is not None else ts.replace(tzinfo=timezone.utc)
    # Handle ISO-8601 strings, replacing trailing 'Z' with UTC offset
    clean = ts.replace("Z", "+00:00")
    dt = datetime.fromisoformat(clean)
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)

# ---------------------------------------------------------------------------
# SQL statements
# ---------------------------------------------------------------------------
_INSERT_TELEMETRY = """
INSERT INTO {db}.telemetry_events (
    event_id, vehicle_id, timestamp_utc,
    latitude, longitude,
    speed_kmh, engine_temp_c, battery_soc_pct,
    tire_pressure_bar, vibration_hz,
    is_anomaly, anomaly_type
) VALUES
""".strip()

_INSERT_ANOMALY = """
INSERT INTO {db}.anomaly_alerts (
    vehicle_id, event_id, timestamp_utc,
    metric_name, current_value,
    mean_value, std_value, z_score,
    threshold_type, severity
) VALUES
""".strip()

_MAX_RETRIES: int = 3
_BASE_BACKOFF_S: float = 0.5


# ---------------------------------------------------------------------------
# ClickHouseWriter
# ---------------------------------------------------------------------------
class ClickHouseWriter:
    """
    Synchronous ClickHouse writer intended to be called from a thread-pool
    executor inside an async event loop.

    Uses a per-call connection from a simple connection factory; clickhouse-driver
    itself is not thread-safe across connections, so we create one per call.
    """

    def __init__(self) -> None:
        self._host = settings.clickhouse_host
        self._port = settings.clickhouse_port
        self._database = settings.clickhouse_database
        self._user = settings.clickhouse_user
        self._password = settings.clickhouse_password

    # ------------------------------------------------------------------
    # Connection factory
    # ------------------------------------------------------------------
    @contextmanager
    def _connection(self) -> Generator[Client, None, None]:
        client = Client(
            host=self._host,
            port=self._port,
            database=self._database,
            user=self._user,
            password=self._password,
            connect_timeout=5,
            send_receive_timeout=30,
            settings={"use_client_time_zone": True},
        )
        try:
            yield client
        finally:
            client.disconnect()

    # ------------------------------------------------------------------
    # Retry wrapper
    # ------------------------------------------------------------------
    def _with_retry(self, fn: object, *args: object) -> object:
        import functools
        callable_fn = fn  # already a callable; kept for type narrowing below
        for attempt in range(1, _MAX_RETRIES + 1):
            try:
                return callable_fn(*args)  # type: ignore[operator]
            except Exception as exc:
                if attempt == _MAX_RETRIES:
                    logger.error(
                        "ClickHouse write failed after {} retries: {}", _MAX_RETRIES, exc
                    )
                    raise
                backoff = _BASE_BACKOFF_S * (2 ** (attempt - 1))
                logger.warning(
                    "ClickHouse attempt {}/{} failed ({}), retrying in {:.1f}s",
                    attempt,
                    _MAX_RETRIES,
                    exc,
                    backoff,
                )
                time.sleep(backoff)
        return None  # unreachable

    # ------------------------------------------------------------------
    # Public write methods
    # ------------------------------------------------------------------
    def write_batch(self, events: list[TelemetryEvent]) -> int:
        """
        Bulk INSERT *events* into ``telemetry_events``.

        Parameters
        ----------
        events:
            Non-empty list of validated TelemetryEvent objects.

        Returns
        -------
        int
            Number of rows written (0 on empty input).
        """
        if not events:
            return 0

        rows = [
            (
                e.event_id,
                e.vehicle_id,
                _parse_ts(e.timestamp_utc),
                e.latitude,
                e.longitude,
                e.speed_kmh,
                e.engine_temp_c,
                e.battery_soc_pct,
                e.tire_pressure_bar,
                e.vibration_hz,
                int(e.is_anomaly),
                e.anomaly_type,
            )
            for e in events
        ]

        sql = _INSERT_TELEMETRY.format(db=self._database)

        def _do_write() -> None:
            with self._connection() as client:
                client.execute(sql, rows)

        self._with_retry(_do_write)
        logger.debug("ClickHouse: wrote {} telemetry rows", len(rows))
        return len(rows)

    def write_anomaly(self, alert: AnomalyAlert) -> None:
        """
        INSERT a single :class:`~processor.models.AnomalyAlert` into the
        ``anomaly_alerts`` table.
        """
        row = alert.to_clickhouse_row()
        sql = _INSERT_ANOMALY.format(db=self._database)

        def _do_write() -> None:
            with self._connection() as client:
                client.execute(
                    sql,
                    [
                        (
                            row["vehicle_id"],
                            row["event_id"],
                            _parse_ts(str(row["timestamp_utc"])),
                            row["metric_name"],
                            row["current_value"],
                            row["mean_value"],
                            row["std_value"],
                            row["z_score"],
                            row["threshold_type"],
                            row["severity"],
                        )
                    ],
                )

        self._with_retry(_do_write)
        logger.debug(
            "ClickHouse: wrote anomaly alert vehicle={} metric={}",
            alert.vehicle_id,
            alert.metric_name,
        )
