"""
Microbatch buffer — collects events and signals when a flush is due.

Flush is triggered by whichever condition fires first:
  * The buffer has reached ``microbatch_size`` events.
  * ``microbatch_interval_ms`` milliseconds have elapsed since the last flush.

All public methods are thread-safe.
"""
from __future__ import annotations

import threading
import time

from processor.models import TelemetryEvent


class MicrobatchBuffer:
    """
    Thread-safe accumulator that drives bulk ClickHouse writes.

    Parameters
    ----------
    microbatch_size:
        Number of events that triggers a size-based flush.
    microbatch_interval_ms:
        Maximum age (milliseconds) of events before a time-based flush.
    """

    def __init__(
        self,
        microbatch_size: int = 500,
        microbatch_interval_ms: int = 200,
    ) -> None:
        self._size_limit = microbatch_size
        self._interval_s = microbatch_interval_ms / 1000.0
        self._buffer: list[TelemetryEvent] = []
        self._last_flush_ts: float = time.monotonic()
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def add(self, event: TelemetryEvent) -> None:
        """Append *event* to the buffer.  Thread-safe."""
        with self._lock:
            self._buffer.append(event)

    def should_flush(self) -> bool:
        """
        Return ``True`` when either flush condition is satisfied.

        Does **not** mutate the buffer; call :meth:`flush` to retrieve and
        clear the accumulated events.
        """
        with self._lock:
            return self._check_flush_locked()

    def flush(self) -> list[TelemetryEvent]:
        """
        Atomically drain and return all buffered events, then reset the
        flush timer.

        Returns an empty list if the buffer is empty.
        """
        with self._lock:
            events = self._buffer.copy()
            self._buffer.clear()
            self._last_flush_ts = time.monotonic()
            return events

    def size(self) -> int:
        """Return current buffer depth.  Thread-safe."""
        with self._lock:
            return len(self._buffer)

    # ------------------------------------------------------------------
    # Internal helpers (must be called with _lock held)
    # ------------------------------------------------------------------
    def _check_flush_locked(self) -> bool:
        if len(self._buffer) >= self._size_limit:
            return True
        elapsed = time.monotonic() - self._last_flush_ts
        return elapsed >= self._interval_s
