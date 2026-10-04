"""
ClickHouse client wrapper using `clickhouse-connect` (HTTP transport).

clickhouse-connect's `get_client()` is synchronous but each query call
releases the GIL and is I/O-bound, so it works acceptably inside
FastAPI route handlers executed in the default threadpool executor.
For pure async usage, wrap calls with `asyncio.to_thread()` as shown
in the helper below.
"""

from __future__ import annotations

import asyncio
from typing import Any

import clickhouse_connect
from clickhouse_connect.driver.client import Client
from loguru import logger

from .config import settings

# ── Module-level singleton ────────────────────────────────────────────────────
_client: Client | None = None


def _build_client() -> Client:
    """Create and return a new clickhouse-connect Client."""
    return clickhouse_connect.get_client(
        host=settings.clickhouse_host,
        port=settings.clickhouse_port,
        database=settings.clickhouse_db,
        username=settings.clickhouse_user,
        password=settings.clickhouse_password,
        connect_timeout=10,
        send_receive_timeout=30,
        compress=True,
    )


def get_client() -> Client:
    """Return the module-level ClickHouse client, creating it if needed."""
    global _client
    if _client is None:
        logger.info(
            "Initialising ClickHouse client → {}:{}/{}",
            settings.clickhouse_host,
            settings.clickhouse_port,
            settings.clickhouse_db,
        )
        _client = _build_client()
    return _client


def close_client() -> None:
    """Close and discard the current ClickHouse client."""
    global _client
    if _client is not None:
        try:
            _client.close()
        except Exception:  # noqa: BLE001
            pass
        finally:
            _client = None
            logger.info("ClickHouse client closed.")


async def execute_query(query: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """
    Execute *query* against ClickHouse and return results as a list of dicts.

    Runs the synchronous clickhouse-connect call in a thread so as not to
    block the event loop.

    Parameters
    ----------
    query:
        Parameterised SQL string.  Use ``{name:Type}`` placeholders as
        required by clickhouse-connect's server-side binding.
    params:
        Optional mapping of parameter names → values.
    """

    def _run() -> list[dict[str, Any]]:
        client = get_client()
        result = client.query(query, parameters=params or {})
        column_names: list[str] = result.column_names  # type: ignore[assignment]
        return [dict(zip(column_names, row)) for row in result.result_rows]

    return await asyncio.to_thread(_run)
