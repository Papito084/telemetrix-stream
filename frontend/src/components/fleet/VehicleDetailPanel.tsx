import { X, Loader2 } from 'lucide-react';
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
} from 'recharts';
import type { VehicleMetricPoint } from '../../types/telemetry';
import { useVehicleHistory } from '../../hooks/useVehicleHistory';

interface VehicleDetailPanelProps {
  vehicleId: string;
  onClose: () => void;
}

interface MetricDef {
  key: keyof VehicleMetricPoint;
  label: string;
  unit: string;
  color: string;
}

const METRICS: MetricDef[] = [
  { key: 'speed_kmh',        label: 'Speed',          unit: 'km/h', color: '#06b6d4' },
  { key: 'engine_temp_c',    label: 'Engine Temp',    unit: '°C',   color: '#f59e0b' },
  { key: 'battery_soc_pct',  label: 'Battery SOC',    unit: '%',    color: '#10b981' },
  { key: 'tire_pressure_bar',label: 'Tire Pressure',  unit: 'bar',  color: '#a78bfa' },
  { key: 'vibration_hz',     label: 'Vibration',      unit: 'Hz',   color: '#f87171' },
];

function timeLabel(iso: string): string {
  return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

interface MiniChartProps {
  data: VehicleMetricPoint[];
  metricKey: keyof VehicleMetricPoint;
  label: string;
  unit: string;
  color: string;
}

function MiniChart({ data, metricKey, label, unit, color }: MiniChartProps) {
  const chartData = data.map(p => ({
    t: timeLabel(p.timestamp_utc),
    v: p[metricKey] as number,
    anomaly: p.is_anomaly,
  }));

  const values = chartData.map(d => d.v);
  const min = values.length ? Math.min(...values) : 0;
  const max = values.length ? Math.max(...values) : 100;
  const latest = values[values.length - 1];

  return (
    <div className="bg-telemetrix-bg rounded-lg border border-telemetrix-border p-3">
      <div className="flex items-center justify-between mb-2">
        <span className="text-[10px] font-mono text-telemetrix-muted uppercase tracking-widest">
          {label}
        </span>
        <span className="text-sm font-mono font-bold tabular-nums" style={{ color }}>
          {latest !== undefined ? `${latest.toFixed(1)} ${unit}` : '—'}
        </span>
      </div>
      <div style={{ height: 80 }}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={chartData} margin={{ top: 2, right: 2, bottom: 0, left: 0 }}>
            <XAxis dataKey="t" hide />
            <YAxis
              domain={[min * 0.95, max * 1.05]}
              hide
            />
            <Tooltip
              content={({ active, payload }) => {
                if (!active || !payload?.length) return null;
                const d = payload[0];
                return (
                  <div className="bg-slate-900 border border-telemetrix-border rounded px-2 py-1 text-[10px] font-mono shadow">
                    <span style={{ color }}>{(d.value as number).toFixed(2)} {unit}</span>
                  </div>
                );
              }}
            />
            <Line
              type="monotone"
              dataKey="v"
              stroke={color}
              strokeWidth={1.5}
              dot={(props) => {
                const { cx, cy, payload } = props as { cx: number; cy: number; payload: { anomaly: boolean } };
                if (!payload.anomaly) return <g key={`dot-${cx}-${cy}`} />;
                return (
                  <circle
                    key={`anomaly-${cx}-${cy}`}
                    cx={cx}
                    cy={cy}
                    r={3}
                    fill="#ef4444"
                    stroke="#0f172a"
                    strokeWidth={1}
                  />
                );
              }}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

/**
 * Slide-in panel showing per-metric sparklines for a selected vehicle.
 */
export function VehicleDetailPanel({ vehicleId, onClose }: VehicleDetailPanelProps) {
  const { history, isLoading } = useVehicleHistory(vehicleId);

  return (
    <div className="flex flex-col h-full bg-telemetrix-surface border-l border-telemetrix-border w-80 flex-shrink-0">
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-telemetrix-border flex-shrink-0">
        <div>
          <p className="text-[10px] font-mono text-telemetrix-muted uppercase tracking-widest">
            Vehicle Detail
          </p>
          <p className="text-sm font-mono font-bold text-cyan-400 mt-0.5">{vehicleId}</p>
        </div>
        <button
          onClick={onClose}
          className="text-telemetrix-muted hover:text-slate-300 transition-colors p-1 rounded hover:bg-slate-700"
          aria-label="Close detail panel"
        >
          <X size={16} />
        </button>
      </div>

      {/* Content */}
      <div className="flex-1 overflow-y-auto p-3 space-y-3">
        {isLoading ? (
          <div className="flex items-center justify-center h-40 gap-2 text-telemetrix-muted text-xs font-mono">
            <Loader2 size={16} className="animate-spin" />
            Loading history…
          </div>
        ) : history.length === 0 ? (
          <div className="flex items-center justify-center h-40 text-telemetrix-muted text-xs font-mono">
            No history available
          </div>
        ) : (
          METRICS.map(m => (
            <MiniChart
              key={m.key as string}
              data={history}
              metricKey={m.key}
              label={m.label}
              unit={m.unit}
              color={m.color}
            />
          ))
        )}
      </div>

      {/* Footer */}
      {history.length > 0 && (
        <div className="px-4 py-2 border-t border-telemetrix-border flex-shrink-0">
          <p className="text-[9px] font-mono text-telemetrix-muted">
            {history.length} data points · last {timeLabel(history[history.length - 1].timestamp_utc)}
          </p>
        </div>
      )}
    </div>
  );
}
