import type { MetricsOverview } from '../../types/telemetry';
import {
  Activity,
  Clock,
  AlertTriangle,
  Car,
  Zap,
} from 'lucide-react';
import clsx from 'clsx';

interface MetricsBarProps {
  metrics: MetricsOverview | null;
  isLoading: boolean;
}

function fmt(n: number): string {
  if (typeof n !== 'number' || isNaN(n)) return '0';
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`;
  return n.toLocaleString();
}

interface CardDef {
  key: keyof MetricsOverview;
  label: string;
  icon: React.ReactNode;
  unit?: string;
  colorFn?: (v: number) => string;
  formatter?: (v: number) => string;
}

const CARDS: CardDef[] = [
  {
    key: 'total_events',
    label: 'Total Events',
    icon: <Activity size={16} />,
    formatter: fmt,
  },
  {
    key: 'events_last_hour',
    label: 'Events / Hour',
    icon: <Clock size={16} />,
    formatter: fmt,
  },
  {
    key: 'anomalies_last_hour',
    label: 'Anomalies / Hour',
    icon: <AlertTriangle size={16} />,
    formatter: (v) => v.toLocaleString(),
    colorFn: (v) =>
      v === 0
        ? 'text-slate-100'
        : v > 100
        ? 'text-telemetrix-red animate-glow-red'
        : 'text-telemetrix-amber animate-pulse-amber',
  },
  {
    key: 'active_vehicles',
    label: 'Active Vehicles',
    icon: <Car size={16} />,
    formatter: (v) => v.toLocaleString(),
  },
  {
    key: 'p50_latency_ms',
    label: 'Ingest Latency (P50)',
    icon: <Zap size={16} />,
    unit: 'ms',
    formatter: (v) => `${v.toFixed(1)} ms`,
    colorFn: (v) => (v > 50 ? 'text-telemetrix-amber' : 'text-telemetrix-emerald'),
  },
];

function Skeleton() {
  return (
    <div className="h-7 w-20 bg-slate-700/50 rounded animate-pulse" />
  );
}

/** Horizontal row of key-metric stat cards. */
export function MetricsBar({ metrics, isLoading }: MetricsBarProps) {
  return (
    <div className="grid grid-cols-2 md:grid-cols-5 gap-3 px-4 py-3 bg-telemetrix-bg border-b border-telemetrix-border flex-shrink-0">
      {CARDS.map(({ key, label, icon, unit, colorFn, formatter }) => {
        const val = metrics?.[key];
        const raw = typeof val === 'number' && !isNaN(val) ? val : 0;
        const display = formatter ? formatter(raw) : String(raw);
        const valueColor = colorFn ? colorFn(raw) : 'text-slate-100';

        return (
          <div
            key={key}
            className="flex items-center gap-3 px-4 py-3 bg-telemetrix-surface rounded-lg border border-telemetrix-border"
          >
            <div className="flex items-center justify-center w-8 h-8 rounded-md bg-slate-700/60 text-telemetrix-muted flex-shrink-0">
              {icon}
            </div>
            <div className="min-w-0">
              <p className="text-[10px] font-mono text-telemetrix-muted uppercase tracking-widest truncate">
                {label}
              </p>
              <div className="flex items-baseline gap-1 mt-0.5">
                {isLoading && !metrics ? (
                  <Skeleton />
                ) : (
                  <span
                    className={clsx(
                      'text-xl font-mono font-bold tabular-nums leading-tight',
                      valueColor
                    )}
                  >
                    {display}
                  </span>
                )}
                {unit && (
                  <span className="text-xs text-telemetrix-muted font-mono">
                    {unit}
                  </span>
                )}
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}
