import { useEffect, useRef, useState, useCallback } from 'react';
import type { MetricsOverview } from '../types/telemetry';

const POLL_INTERVAL_MS = 5_000;

interface UseMetricsReturn {
  metrics: MetricsOverview | null;
  isLoading: boolean;
  error: string | null;
}

/**
 * Polls GET /api/v1/metrics/overview every 5 seconds.
 * Aborts in-flight requests on unmount to prevent state updates on
 * unmounted components.
 */
export function useMetrics(): UseMetricsReturn {
  const [metrics, setMetrics] = useState<MetricsOverview | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const fetchMetrics = useCallback(async () => {
    abortRef.current?.abort();
    const ctrl = new AbortController();
    abortRef.current = ctrl;

    try {
      const res = await fetch('/api/v1/metrics/overview', { signal: ctrl.signal });
      if (!res.ok) throw new Error(`HTTP ${res.status}: ${res.statusText}`);
      const data: MetricsOverview = await res.json();
      setMetrics(data);
      setError(null);
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') return;
      setError(err instanceof Error ? err.message : 'Unknown error');
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchMetrics();
    const interval = setInterval(() => void fetchMetrics(), POLL_INTERVAL_MS);
    return () => {
      clearInterval(interval);
      abortRef.current?.abort();
    };
  }, [fetchMetrics]);

  return { metrics, isLoading, error };
}
