import { useState, useEffect, useMemo } from 'react';
import { Loader2, RefreshCw, AlertOctagon, AlertTriangle, Search, Filter } from 'lucide-react';
import clsx from 'clsx';
import type { AnomalyEvent } from '../types/telemetry';
import { StatusBadge } from '../components/common/StatusBadge';

const METRIC_LABELS: Record<string, { name: string; unit: string }> = {
  speed_kmh:         { name: 'Vehicle Speed', unit: 'km/h' },
  engine_temp_c:     { name: 'Engine Temp',   unit: '°C' },
  battery_soc_pct:   { name: 'Battery SoC',   unit: '%' },
  tire_pressure_bar: { name: 'Tire Pressure', unit: 'bar' },
  vibration_hz:      { name: 'Vibration',     unit: 'Hz' },
};

function formatValue(metric: string, val: number): string {
  const safeVal = Number.isFinite(val) ? val : 0;
  const cfg = METRIC_LABELS[metric];
  return cfg ? `${safeVal.toFixed(1)} ${cfg.unit}` : safeVal.toFixed(2);
}

function formatRelativeTime(isoString?: string): string {
  if (!isoString) return '—';
  const ts = new Date(isoString).getTime();
  if (!Number.isFinite(ts)) return '—';
  const diffSec = Math.max(0, Math.floor((Date.now() - ts) / 1000));
  if (diffSec < 60) return `${diffSec}s ago`;
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
  return `${Math.floor(diffSec / 3600)}h ago`;
}

/**
 * AnomaliesPage — Tabular exploration of historical anomalies stored in ClickHouse.
 * Consumes GET /api/v1/metrics/anomalies?limit=50 (with optional severity filter).
 */
export function AnomaliesPage() {
  const [anomalies, setAnomalies] = useState<AnomalyEvent[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [severityFilter, setSeverityFilter] = useState<'ALL' | 'CRITICAL' | 'WARNING'>('ALL');
  const [searchQuery, setSearchQuery] = useState('');
  const [limit, setLimit] = useState(50);
  const [lastRefreshed, setLastRefreshed] = useState<Date>(new Date());

  async function fetchAnomalies() {
    setIsLoading(true);
    try {
      let url = `/api/v1/metrics/anomalies?limit=${limit}`;
      if (severityFilter !== 'ALL') {
        url += `&severity=${severityFilter}`;
      }
      const res = await fetch(url);
      if (!res.ok) throw new Error(`HTTP ${res.status}: ${res.statusText}`);
      const raw = await res.json();
      const list: AnomalyEvent[] = Array.isArray(raw) ? raw : (raw.anomalies || []);
      setAnomalies(list);
      setError(null);
      setLastRefreshed(new Date());
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load anomalies');
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    void fetchAnomalies();
    const interval = setInterval(() => void fetchAnomalies(), 10_000);
    return () => clearInterval(interval);
  }, [severityFilter, limit]);

  // Filter anomalies by search query
  const filtered = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return anomalies;
    return anomalies.filter(a => {
      const vId = (a.vehicle_id || '').toLowerCase();
      const mName = (a.metric_name || '').toLowerCase();
      const aType = (a.anomaly_type || '').toLowerCase();
      return vId.includes(q) || mName.includes(q) || aType.includes(q);
    });
  }, [anomalies, searchQuery]);

  const criticalCount = useMemo(
    () => anomalies.filter(a => (a.severity || '').toUpperCase() === 'CRITICAL').length,
    [anomalies]
  );
  const warningCount = useMemo(
    () => anomalies.filter(a => (a.severity || '').toUpperCase() === 'WARNING').length,
    [anomalies]
  );

  return (
    <div className="flex flex-col flex-1 min-w-0 min-h-0 p-6 gap-4 overflow-hidden">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 flex-shrink-0">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-lg font-bold text-slate-100 tracking-wide">Anomaly Explorer</h1>
            <span className="px-2 py-0.5 text-[10px] font-mono bg-red-950/60 text-telemetrix-red border border-telemetrix-red/30 rounded">
              ClickHouse OLAP
            </span>
          </div>
          <p className="text-xs font-mono text-telemetrix-muted mt-0.5">
            Real-time anomaly alerts · sliding window Z-score detections · Last sync: {lastRefreshed.toLocaleTimeString()}
          </p>
        </div>

        {/* Action Controls */}
        <div className="flex items-center gap-2">
          <select
            value={limit}
            onChange={(e) => setLimit(Number(e.target.value))}
            className="bg-telemetrix-surface border border-telemetrix-border text-slate-300 text-xs font-mono rounded px-2.5 py-1.5 focus:outline-none focus:border-telemetrix-cyan"
          >
            <option value={25}>Limit 25</option>
            <option value={50}>Limit 50</option>
            <option value={100}>Limit 100</option>
            <option value={200}>Limit 200</option>
          </select>

          <button
            onClick={() => void fetchAnomalies()}
            disabled={isLoading}
            className="flex items-center gap-1.5 px-3 py-1.5 bg-slate-800 hover:bg-slate-700 text-slate-200 border border-telemetrix-border rounded text-xs font-mono transition-colors disabled:opacity-50"
            title="Refresh anomalies"
          >
            <RefreshCw size={13} className={clsx(isLoading && 'animate-spin text-telemetrix-cyan')} />
            Refresh
          </button>
        </div>
      </div>

      {/* KPI Ribbon */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 flex-shrink-0">
        <div className="flex items-center justify-between p-3.5 bg-telemetrix-surface border border-telemetrix-border rounded-lg">
          <div>
            <span className="text-[10px] font-mono uppercase tracking-wider text-telemetrix-muted">Total Sampled</span>
            <div className="text-lg font-mono font-bold text-slate-100">{anomalies.length}</div>
          </div>
          <Filter size={18} className="text-telemetrix-muted" />
        </div>

        <div className="flex items-center justify-between p-3.5 bg-telemetrix-surface border border-red-950/40 rounded-lg">
          <div>
            <span className="text-[10px] font-mono uppercase tracking-wider text-red-400">Critical Severity</span>
            <div className="text-lg font-mono font-bold text-telemetrix-red">{criticalCount}</div>
          </div>
          <AlertOctagon size={18} className="text-telemetrix-red" />
        </div>

        <div className="flex items-center justify-between p-3.5 bg-telemetrix-surface border border-amber-950/40 rounded-lg">
          <div>
            <span className="text-[10px] font-mono uppercase tracking-wider text-amber-400">Warning Severity</span>
            <div className="text-lg font-mono font-bold text-telemetrix-amber">{warningCount}</div>
          </div>
          <AlertTriangle size={18} className="text-telemetrix-amber" />
        </div>
      </div>

      {/* Search & Filter Toolbar */}
      <div className="flex flex-col sm:flex-row items-center justify-between gap-3 p-3 bg-telemetrix-surface border border-telemetrix-border rounded-lg flex-shrink-0">
        <div className="relative w-full sm:w-72">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-telemetrix-muted" />
          <input
            type="text"
            placeholder="Search vehicle ID, metric..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full bg-slate-900 border border-telemetrix-border rounded pl-9 pr-3 py-1.5 text-xs font-mono text-slate-200 placeholder-telemetrix-muted focus:outline-none focus:border-telemetrix-cyan"
          />
        </div>

        {/* Severity Tabs */}
        <div className="flex items-center gap-1.5 self-start sm:self-auto">
          {(['ALL', 'CRITICAL', 'WARNING'] as const).map((sev) => (
            <button
              key={sev}
              onClick={() => setSeverityFilter(sev)}
              className={clsx(
                'px-3 py-1 text-xs font-mono rounded transition-colors border',
                severityFilter === sev
                  ? 'bg-slate-700 text-slate-100 border-slate-500 font-semibold'
                  : 'bg-slate-900 text-telemetrix-muted border-telemetrix-border hover:text-slate-200'
              )}
            >
              {sev}
            </button>
          ))}
        </div>
      </div>

      {/* Error Banner */}
      {error && (
        <div className="px-4 py-3 bg-red-950/40 border border-telemetrix-red/30 rounded-lg text-xs font-mono text-telemetrix-red flex-shrink-0">
          {error}
        </div>
      )}

      {/* Anomalies Table */}
      <div className="flex-1 min-h-0 overflow-auto rounded-lg border border-telemetrix-border bg-slate-900/60">
        <table className="w-full text-xs font-mono border-collapse">
          <thead className="sticky top-0 z-10 bg-telemetrix-surface border-b border-telemetrix-border">
            <tr>
              <th className="px-4 py-3 text-left font-semibold uppercase tracking-widest text-telemetrix-muted">
                Timestamp
              </th>
              <th className="px-4 py-3 text-left font-semibold uppercase tracking-widest text-telemetrix-muted">
                Vehicle ID
              </th>
              <th className="px-4 py-3 text-left font-semibold uppercase tracking-widest text-telemetrix-muted">
                Metric
              </th>
              <th className="px-4 py-3 text-right font-semibold uppercase tracking-widest text-telemetrix-muted">
                Value
              </th>
              <th className="px-4 py-3 text-right font-semibold uppercase tracking-widest text-telemetrix-muted">
                Z-Score
              </th>
              <th className="px-4 py-3 text-center font-semibold uppercase tracking-widest text-telemetrix-muted">
                Type
              </th>
              <th className="px-4 py-3 text-right font-semibold uppercase tracking-widest text-telemetrix-muted">
                Severity
              </th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((item, idx) => {
              const sevUpper = (item.severity || 'WARNING').toUpperCase();
              const isCrit = sevUpper === 'CRITICAL';
              const zVal = Number(item.z_score);
              const zDisplay = Number.isFinite(zVal)
                ? `${zVal > 0 ? '+' : ''}${zVal.toFixed(2)}σ`
                : '—';

              return (
                <tr
                  key={`${item.vehicle_id}-${item.timestamp_utc}-${idx}`}
                  className="border-b border-telemetrix-border hover:bg-slate-800/40 transition-colors"
                >
                  <td className="px-4 py-3 text-slate-400 whitespace-nowrap">
                    <span title={item.timestamp_utc}>{formatRelativeTime(item.timestamp_utc)}</span>
                  </td>
                  <td className="px-4 py-3 text-cyan-400 font-semibold whitespace-nowrap">
                    {item.vehicle_id}
                  </td>
                  <td className="px-4 py-3 text-slate-200 whitespace-nowrap">
                    <span className="font-semibold">{METRIC_LABELS[item.metric_name]?.name || item.metric_name}</span>
                    <span className="text-[10px] text-telemetrix-muted ml-1 font-mono">({item.metric_name})</span>
                  </td>
                  <td className="px-4 py-3 text-right font-semibold text-slate-200 tabular-nums whitespace-nowrap">
                    {formatValue(item.metric_name, item.current_value)}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums whitespace-nowrap">
                    <span
                      className={clsx(
                        'px-1.5 py-0.5 rounded text-[11px] font-bold',
                        isCrit
                          ? 'bg-red-950/60 text-telemetrix-red border border-telemetrix-red/30'
                          : 'bg-amber-950/60 text-telemetrix-amber border border-telemetrix-amber/30'
                      )}
                    >
                      {zDisplay}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-center whitespace-nowrap">
                    <span className="px-2 py-0.5 rounded text-[10px] bg-slate-800 text-slate-400 border border-telemetrix-border uppercase">
                      {item.anomaly_type || 'zscore'}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right whitespace-nowrap">
                    <StatusBadge
                      variant={isCrit ? 'critical' : 'warning'}
                      label={sevUpper}
                    />
                  </td>
                </tr>
              );
            })}

            {filtered.length === 0 && !isLoading && (
              <tr>
                <td colSpan={7} className="px-4 py-12 text-center text-telemetrix-muted font-mono">
                  No anomalies match the current filters.
                </td>
              </tr>
            )}

            {isLoading && filtered.length === 0 && (
              <tr>
                <td colSpan={7} className="px-4 py-12 text-center text-telemetrix-muted font-mono">
                  <div className="flex items-center justify-center gap-2">
                    <Loader2 size={16} className="animate-spin text-telemetrix-cyan" />
                    <span>Loading anomaly history...</span>
                  </div>
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
