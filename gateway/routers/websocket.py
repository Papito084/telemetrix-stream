"""
Router: /api/v1/ws/live

WebSocket endpoint that pushes real-time anomaly events (sourced from Kafka)
and periodic fleet throughput snapshots to all connected clients.
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from loguru import logger

from ..database import execute_query

router = APIRouter(tags=["websocket"])

# ── Throughput query (snapshot, no MV write lag) ──────────────────────────────

_SQL_LIVE_THROUGHPUT = """
SELECT
    toStartOfSecond(timestamp_utc) AS ts,
    count()                        AS events_per_second,
    countIf(is_anomaly = 1)        AS anomaly_count
FROM telemetry_events
WHERE timestamp_utc >= now() - INTERVAL 5 SECOND
GROUP BY ts
ORDER BY ts DESC
LIMIT 1
"""

# Interval constants (seconds)
_THROUGHPUT_INTERVAL: float = 1.0
_PING_INTERVAL: float = 30.0


# ── Connection Manager ────────────────────────────────────────────────────────


class ConnectionManager:
    """Tracks and broadcasts to all active WebSocket connections."""

    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections.add(websocket)
        logger.info("WS connected. Total clients: {}", len(self._connections))

    def disconnect(self, websocket: WebSocket) -> None:
        self._connections.discard(websocket)
        logger.info("WS disconnected. Remaining clients: {}", len(self._connections))

    async def broadcast(self, payload: dict[str, Any]) -> None:
        """Send *payload* as JSON to every connected client, dropping dead ones."""
        if not self._connections:
            return
        message = json.dumps(payload, default=str)
        dead: list[WebSocket] = []
        for ws in list(self._connections):
            try:
                await ws.send_text(message)
            except Exception:  # noqa: BLE001
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)

    @property
    def count(self) -> int:
        return len(self._connections)


# Module-level manager shared between the router and the Kafka consumer callback.
manager = ConnectionManager()


# ── Kafka anomaly injection (called from background thread in main.py) ─────────


async def broadcast_anomaly(payload: dict[str, Any]) -> None:
    """
    Coroutine to be scheduled on the running event loop from the Kafka
    consumer thread (via ``asyncio.run_coroutine_threadsafe``).
    """
    await manager.broadcast({"type": "anomaly", **payload})


# ── Throughput broadcaster task ───────────────────────────────────────────────


async def _throughput_broadcaster() -> None:
    """
    Background coroutine: every second queries ClickHouse for the latest
    throughput snapshot and broadcasts it to all WebSocket clients.
    """
    while True:
        await asyncio.sleep(_THROUGHPUT_INTERVAL)
        if manager.count == 0:
            continue
        try:
            rows = await execute_query(_SQL_LIVE_THROUGHPUT)
            if rows:
                row = rows[0]
                payload = {
                    "type": "throughput",
                    "timestamp_utc": str(row["ts"]),
                    "events_per_second": int(row["events_per_second"]),
                    "anomaly_count": int(row["anomaly_count"]),
                }
                await manager.broadcast(payload)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Throughput query failed: {}", exc)


# Expose so main.py can create the task inside the lifespan.
throughput_broadcaster = _throughput_broadcaster


# ── WebSocket endpoint ────────────────────────────────────────────────────────


@router.websocket("/api/v1/ws/live")
async def websocket_live(websocket: WebSocket) -> None:
    """
    Accept a WebSocket connection and stream real-time telemetry events.

    **Message types emitted:**

    | ``type``       | Description                              |
    |----------------|------------------------------------------|
    | ``anomaly``    | Anomaly detected on a vehicle            |
    | ``throughput`` | Fleet events/sec snapshot (every 1 s)    |
    | ``ping``       | Keepalive sent every 30 s                |
    """
    await manager.connect(websocket)
    last_ping: float = time.monotonic()

    try:
        while True:
            now = time.monotonic()
            # Send a keepalive ping every 30 seconds.
            if now - last_ping >= _PING_INTERVAL:
                try:
                    await websocket.send_text(json.dumps({"type": "ping"}))
                    last_ping = now
                except Exception:  # noqa: BLE001
                    break

            # Wait for any client message (pong / command) with a short timeout
            # so we can check the ping timer without blocking indefinitely.
            try:
                data = await asyncio.wait_for(websocket.receive_text(), timeout=1.0)
                logger.debug("WS message from client: {}", data)
            except asyncio.TimeoutError:
                pass  # Normal — loop back and check ping timer.
            except WebSocketDisconnect:
                break

    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(websocket)
