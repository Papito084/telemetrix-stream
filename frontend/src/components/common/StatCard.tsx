import clsx from 'clsx';
import { TrendingUp, TrendingDown, Minus } from 'lucide-react';

interface TrendProps {
  delta: number;       // positive = up, negative = down
  unit?: string;
}

interface StatCardProps {
  title: string;
  value: string | number;
  unit?: string;
  trend?: TrendProps;
  icon?: React.ReactNode;
  className?: string;
  valueClassName?: string;
}

function TrendIndicator({ delta, unit }: TrendProps) {
  if (delta === 0)
    return (
      <span className="flex items-center gap-0.5 text-xs text-telemetrix-muted">
        <Minus size={12} /> —
      </span>
    );
  const up = delta > 0;
  return (
    <span
      className={clsx(
        'flex items-center gap-0.5 text-xs font-mono',
        up ? 'text-telemetrix-emerald' : 'text-telemetrix-red'
      )}
    >
      {up ? <TrendingUp size={12} /> : <TrendingDown size={12} />}
      {up ? '+' : ''}
      {delta.toFixed(1)}
      {unit}
    </span>
  );
}

/** Reusable stat card: dark surface with title, large monospace value, optional trend. */
export function StatCard({
  title,
  value,
  unit,
  trend,
  icon,
  className,
  valueClassName,
}: StatCardProps) {
  return (
    <div
      className={clsx(
        'flex flex-col gap-2 p-4 bg-telemetrix-surface rounded-lg border border-telemetrix-border',
        className
      )}
    >
      <div className="flex items-center justify-between">
        <span className="text-xs font-mono text-telemetrix-muted uppercase tracking-widest">
          {title}
        </span>
        {icon && <span className="text-telemetrix-muted">{icon}</span>}
      </div>

      <div className="flex items-baseline gap-1.5">
        <span
          className={clsx(
            'text-2xl font-mono font-bold tabular-nums text-slate-100',
            valueClassName
          )}
        >
          {value}
        </span>
        {unit && (
          <span className="text-sm font-mono text-telemetrix-muted">{unit}</span>
        )}
      </div>

      {trend !== undefined && <TrendIndicator {...trend} />}
    </div>
  );
}
