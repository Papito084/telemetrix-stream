import { useState, useEffect } from 'react';
import { Loader2 } from 'lucide-react';
import type { Vehicle } from '../types/telemetry';
import { VehicleTable } from '../components/fleet/VehicleTable';
import { VehicleDetailPanel } from '../components/fleet/VehicleDetailPanel';

/**
 * Fleet page — sortable vehicle table with a slide-in detail panel.
 */
export function FleetPage() {
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      setIsLoading(true);
      try {
        const res = await fetch('/api/v1/vehicles/');
        if (!res.ok) throw new Error(`HTTP ${res.status}: ${res.statusText}`);
        const raw = await res.json();
        const data: Vehicle[] = Array.isArray(raw) ? raw : (raw.vehicles || []);
        if (!cancelled) {
          setVehicles(data);
          setError(null);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to load vehicles');
        }
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    }

    void load();
    const interval = setInterval(() => void load(), 15_000); // refresh every 15s
    return () => { cancelled = true; clearInterval(interval); };
  }, []);

  return (
    <div className="flex h-full min-h-0">
      {/* Main table area */}
      <div className="flex flex-col flex-1 min-w-0 p-6 gap-4">
        {/* Page header */}
        <div className="flex items-center justify-between flex-shrink-0">
          <div>
            <h1 className="text-lg font-bold text-slate-100 tracking-wide">Fleet Overview</h1>
            <p className="text-xs font-mono text-telemetrix-muted mt-0.5">
              {vehicles.length} vehicles tracked · refreshes every 15s
            </p>
          </div>
          {isLoading && (
            <Loader2 size={16} className="animate-spin text-telemetrix-muted" />
          )}
        </div>

        {/* Error state */}
        {error && (
          <div className="px-4 py-3 bg-red-950/40 border border-telemetrix-red/30 rounded-lg text-xs font-mono text-telemetrix-red">
            {error}
          </div>
        )}

        {/* Table */}
        <div className="flex-1 min-h-0 overflow-auto">
          <VehicleTable
            vehicles={vehicles}
            selectedId={selectedId}
            onSelect={(id) =>
              setSelectedId(prev => (prev === id ? null : id))
            }
          />
        </div>
      </div>

      {/* Detail drawer */}
      {selectedId && (
        <VehicleDetailPanel
          vehicleId={selectedId}
          onClose={() => setSelectedId(null)}
        />
      )}
    </div>
  );
}
