import { useMemo } from 'react';
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from 'recharts';
import type { FleetThroughput } from '../../types/telemetry';

interface ThroughputChartProps {
  data: FleetThroughput[];
}

interface ChartPoint {
  secondsAgo: string;
  events: number;
  anomalies: number;
}

const CYAN = '#06b6d4';
const AMBER = '#f59e0b';

function CustomTooltip({
  active,
  payload,
  label,
}: {
  active?: boolean;
  payload?: Array<{ value: number; name: string; color: string }>;
  label?: string;
}) {
  if (!active || !payload?.length) return null;
  return (
    <div className="bg-slate-900 border border-telemetrix-border rounded px-3 py-2 text-xs font-mono shadow-xl">
      <p className="text-telemetrix-muted mb-1">{label}</p>
      {payload.map((p) => (
        <p key={p.name} style={{ color: p.color }}>
          {p.name}: <span className="font-bold">{p.value.toLocaleString()}</span>
        </p>
      ))}
    </div>
  );
}

/**
 * Dark Recharts AreaChart showing events/sec and anomaly count
 * over the last 60 telemetry snapshots.
 */
export function ThroughputChart({ data }: ThroughputChartProps) {
  const chartData: ChartPoint[] = useMemo(() => {
    const safeData = Array.isArray(data) ? data : [];
    const now = Date.now();
    return safeData
      .filter((d): d is FleetThroughput => Boolean(d && typeof d === 'object'))
      .map((d) => {
        const rawTs = d.timestamp_utc ? new Date(d.timestamp_utc).getTime() : now;
        const validTs = isNaN(rawTs) ? now : rawTs;
        const diffSec = Math.max(0, Math.round((now - validTs) / 1000));
        return {
          secondsAgo: diffSec === 0 ? 'now' : `-${diffSec}s`,
          events: Math.round(Number(d.events_per_second ?? 0)),
          anomalies: Number(d.anomaly_count ?? 0),
        };
      });
  }, [data]);

  if (chartData.length === 0) {
    return (
      <div className="flex items-center justify-center h-full text-telemetrix-muted text-sm font-mono">
        Awaiting throughput data…
      </div>
    );
  }

  return (
    <ResponsiveContainer width="100%" height="100%">
      <AreaChart
        data={chartData}
        margin={{ top: 8, right: 8, bottom: 0, left: 0 }}
      >
        <defs>
          <linearGradient id="gradCyan" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor={CYAN} stopOpacity={0.25} />
            <stop offset="95%" stopColor={CYAN} stopOpacity={0} />
          </linearGradient>
          <linearGradient id="gradAmber" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor={AMBER} stopOpacity={0.3} />
            <stop offset="95%" stopColor={AMBER} stopOpacity={0} />
          </linearGradient>
        </defs>

        <CartesianGrid
          strokeDasharray="3 3"
          stroke="#1e293b"
          vertical={false}
        />

        <XAxis
          dataKey="secondsAgo"
          tick={{ fill: '#475569', fontSize: 10, fontFamily: 'monospace' }}
          tickLine={false}
          axisLine={{ stroke: '#334155' }}
          interval="preserveStartEnd"
        />

        <YAxis
          yAxisId="events"
          tick={{ fill: '#475569', fontSize: 10, fontFamily: 'monospace' }}
          tickLine={false}
          axisLine={false}
          width={45}
          tickFormatter={(v: number) =>
            v >= 1000 ? `${(v / 1000).toFixed(0)}K` : String(v)
          }
        />

        <YAxis
          yAxisId="anomalies"
          orientation="right"
          tick={{ fill: '#b45309', fontSize: 10, fontFamily: 'monospace' }}
          tickLine={false}
          axisLine={false}
          width={30}
        />

        <Tooltip content={<CustomTooltip />} />

        <Area
          yAxisId="events"
          type="monotone"
          dataKey="events"
          name="Events/s"
          stroke={CYAN}
          strokeWidth={2}
          fill="url(#gradCyan)"
          dot={false}
          isAnimationActive={false}
        />

        <Area
          yAxisId="anomalies"
          type="monotone"
          dataKey="anomalies"
          name="Anomalies"
          stroke={AMBER}
          strokeWidth={1.5}
          fill="url(#gradAmber)"
          dot={false}
          isAnimationActive={false}
        />
      </AreaChart>
    </ResponsiveContainer>
  );
}
