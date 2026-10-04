"""
Thread-safe sliding-window buffer for per-vehicle metric statistics.

Each vehicle × metric pair maintains an ordered deque of (timestamp, value)
tuples.  Old entries are evicted on read so memory stays bounded to the window
duration.  A dedicated threading.Lock per vehicle prevents data races under
concurrent consumer threads.
"""
from __future__ import annotations

import math
import threading
from collections import deque
from dataclasses import dataclass
from typing import NamedTuple


# ---------------------------------------------------------------------------
# Public result type
# ---------------------------------------------------------------------------
class WindowStats(NamedTuple):
    """Descriptive statistics over the active window."""

    mean: float
    std: float
    count: int
    min: float
    max: float


# ---------------------------------------------------------------------------
# Internal storage
# ---------------------------------------------------------------------------
@dataclass(slots=True)
class _Entry:
    timestamp: float  # monotonic seconds
    value: float


# ---------------------------------------------------------------------------
# SlidingWindowBuffer
# ---------------------------------------------------------------------------
class SlidingWindowBuffer:
    """
    Stores recent ``(timestamp, value)`` pairs per ``(vehicle_id, field_name)``
    key and supports O(1)-amortised eviction of expired entries.

    Parameters
    ----------
    max_window_seconds:
        Hard upper bound used to size the deques.  Eviction is always
        time-based; this value simply prevents unbounded memory growth when
        callers request very long windows.
    maxlen:
        Maximum deque capacity per (vehicle, field) key.  Acts as a
        secondary cap on top of time-based eviction.
    """

    def __init__(
        self,
        max_window_seconds: int = 300,
        maxlen: int = 10_000,
    ) -> None:
        self._max_window_seconds = max_window_seconds
        self._maxlen = maxlen
        # (vehicle_id, field_name) → deque[_Entry]
        self._data: dict[tuple[str, str], deque[_Entry]] = {}
        # one lock per vehicle_id to allow per-vehicle parallelism
        self._locks: dict[str, threading.Lock] = {}
        self._global_lock = threading.Lock()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _get_lock(self, vehicle_id: str) -> threading.Lock:
        """Return (creating if necessary) the per-vehicle lock."""
        try:
            return self._locks[vehicle_id]
        except KeyError:
            with self._global_lock:
                if vehicle_id not in self._locks:
                    self._locks[vehicle_id] = threading.Lock()
                return self._locks[vehicle_id]

    def _get_deque(self, vehicle_id: str, field_name: str) -> deque[_Entry]:
        """Return (creating if necessary) the deque for a key.  Caller holds lock."""
        key = (vehicle_id, field_name)
        if key not in self._data:
            self._data[key] = deque(maxlen=self._maxlen)
        return self._data[key]

    @staticmethod
    def _evict(buf: deque[_Entry], cutoff: float) -> None:
        """Remove entries older than *cutoff* from the left of the deque."""
        while buf and buf[0].timestamp < cutoff:
            buf.popleft()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def add_event(
        self,
        vehicle_id: str,
        field_name: str,
        value: float,
        timestamp: float,
    ) -> None:
        """
        Append a new observation.

        Parameters
        ----------
        vehicle_id:  Unique vehicle identifier.
        field_name:  Metric name (e.g. ``"speed_kmh"``).
        value:       Observed metric value.
        timestamp:   Monotonic timestamp in seconds (``time.monotonic()``).
        """
        lock = self._get_lock(vehicle_id)
        with lock:
            buf = self._get_deque(vehicle_id, field_name)
            buf.append(_Entry(timestamp=timestamp, value=value))

    def get_window_stats(
        self,
        vehicle_id: str,
        field_name: str,
        window_seconds: float,
    ) -> WindowStats:
        """
        Compute descriptive statistics over the most recent *window_seconds*.

        Old entries are evicted in-place before computing statistics so
        subsequent calls see an up-to-date window without a separate GC pass.

        Returns a ``WindowStats`` with all-zero fields and ``count=0`` when
        no data is available.
        """
        lock = self._get_lock(vehicle_id)
        with lock:
            key = (vehicle_id, field_name)
            if key not in self._data:
                return WindowStats(mean=0.0, std=0.0, count=0, min=0.0, max=0.0)

            buf = self._data[key]
            if not buf:
                return WindowStats(mean=0.0, std=0.0, count=0, min=0.0, max=0.0)

            # Evict stale entries
            cutoff = buf[-1].timestamp - window_seconds
            self._evict(buf, cutoff)

            if not buf:
                return WindowStats(mean=0.0, std=0.0, count=0, min=0.0, max=0.0)

            values = [e.value for e in buf]
            n = len(values)
            mean = sum(values) / n
            variance = sum((v - mean) ** 2 for v in values) / n if n > 1 else 0.0
            std = math.sqrt(variance)
            return WindowStats(
                mean=mean,
                std=std,
                count=n,
                min=min(values),
                max=max(values),
            )

    def vehicle_count(self) -> int:
        """Return the number of distinct vehicles tracked."""
        with self._global_lock:
            return len(self._locks)
