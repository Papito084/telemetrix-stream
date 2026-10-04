import { useEffect, useRef, useState } from 'react';
import type { VehicleMetricPoint } from '../types/telemetry';

interface UseVehicleHistoryReturn {
  history: VehicleMetricPoint[];
  isLoading: boolean;
}

/**
 * Fetches GET /api/v1/vehicles/{vehicleId}/history whenever `vehicleId`
 * changes. Returns an empty array while loading or when vehicleId is null.
 */
export function useVehicleHistory(vehicleId: string | null): UseVehicleHistoryReturn {
  const [history, setHistory] = useState<VehicleMetricPoint[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    if (!vehicleId) {
      setHistory([]);
      setIsLoading(false);
      return;
    }

    abortRef.current?.abort();
    const ctrl = new AbortController();
    abortRef.current = ctrl;

    setIsLoading(true);

    fetch(`/api/v1/vehicles/${encodeURIComponent(vehicleId)}/history`, {
      signal: ctrl.signal,
    })
      .then(async res => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data: any = await res.json();
        const points: VehicleMetricPoint[] = Array.isArray(data)
          ? data
          : Array.isArray(data?.points)
          ? data.points
          : [];
        setHistory(points);
      })
      .catch(err => {
        if (err instanceof DOMException && err.name === 'AbortError') return;
        setHistory([]);
      })
      .finally(() => setIsLoading(false));

    return () => ctrl.abort();
  }, [vehicleId]);

  return { history, isLoading };
}
