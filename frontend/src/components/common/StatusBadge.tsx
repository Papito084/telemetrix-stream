import clsx from 'clsx';
import { WifiOff, AlertOctagon, AlertTriangle, CheckCircle2 } from 'lucide-react';

export type BadgeVariant = 'online' | 'warning' | 'critical' | 'offline';

interface StatusBadgeProps {
  variant: BadgeVariant;
  label?: string;
  className?: string;
}

const VARIANT_CONFIG: Record<
  BadgeVariant,
  { bg: string; text: string; border: string; icon: React.ReactNode }
> = {
  online: {
    bg: 'bg-emerald-950/60',
    text: 'text-telemetrix-emerald',
    border: 'border-telemetrix-emerald/30',
    icon: <CheckCircle2 size={12} strokeWidth={2.5} />,
  },
  warning: {
    bg: 'bg-amber-950/60',
    text: 'text-telemetrix-amber',
    border: 'border-telemetrix-amber/30',
    icon: <AlertTriangle size={12} strokeWidth={2.5} />,
  },
  critical: {
    bg: 'bg-red-950/60',
    text: 'text-telemetrix-red',
    border: 'border-telemetrix-red/30',
    icon: <AlertOctagon size={12} strokeWidth={2.5} />,
  },
  offline: {
    bg: 'bg-slate-800/60',
    text: 'text-telemetrix-muted',
    border: 'border-telemetrix-border',
    icon: <WifiOff size={12} strokeWidth={2.5} />,
  },
};

const DEFAULT_LABELS: Record<BadgeVariant, string> = {
  online: 'ONLINE',
  warning: 'WARNING',
  critical: 'CRITICAL',
  offline: 'OFFLINE',
};

/** Coloured severity/status badge with icon. */
export function StatusBadge({ variant, label, className }: StatusBadgeProps) {
  const cfg = VARIANT_CONFIG[variant];
  return (
    <span
      className={clsx(
        'inline-flex items-center gap-1 px-2 py-0.5',
        'rounded border text-xs font-mono font-semibold tracking-wider uppercase',
        cfg.bg,
        cfg.text,
        cfg.border,
        className
      )}
    >
      {cfg.icon}
      {label ?? DEFAULT_LABELS[variant]}
    </span>
  );
}
