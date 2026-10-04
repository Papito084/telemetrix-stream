import { useRef } from 'react';
import clsx from 'clsx';
import type { AnomalyEvent } from '../../types/telemetry';

interface AnomalyFeedProps {
  anomalies: AnomalyEvent[];
}

function relativeTime(isoStr?: string): string {
  if (!isoStr) return 'just now';
  const ts = new Date(isoStr).getTime();
  if (isNaN(ts)) return 'just now';
  const diffMs = Date.now() - ts;
  const diffSec = Math.max(0, Math.floor(diffMs / 1000));
  if (diffSec < 60) return `${diffSec}s ago`;
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  return `${Math.floor(diffMin / 60)}h ago`;
}

function formatMetricName(name?: string): string {
  if (!name) return 'Unknown Metric';
  return name.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
}

function formatValue(value?: number, metricName?: string): string {
  const v = typeof value === 'number' && !isNaN(value) ? value : 0;
  const m = metricName || '';
  if (m.includes('temp')) return `${v.toFixed(1)} °C`;
  if (m.includes('speed')) return `${v.toFixed(1)} km/h`;
  if (m.includes('battery') || m.includes('soc'))
    return `${v.toFixed(1)} %`;
  if (m.includes('pressure')) return `${v.toFixed(2)} bar`;
  if (m.includes('vibration')) return `${v.toFixed(1)} Hz`;
  return v.toFixed(2);
}

interface AnomalyItemProps {
  event: AnomalyEvent;
  isNew: boolean;
}

function AnomalyItem({ event, isNew }: AnomalyItemProps) {
  const isCritical = event.severity === 'CRITICAL';
  return (
    <div
      className={clsx(
        'flex flex-col gap-1.5 px-3 py-2.5 border-b border-telemetrix-border',
        'hover:bg-slate-800/40 transition-colors',
        isNew && 'animate-slide-in',
        isCritical ? 'border-l-2 border-l-telemetrix-red' : 'border-l-2 border-l-telemetrix-amber'
      )}
    >
      {/* Row 1: vehicle + time */}
      <div className="flex items-center justify-between gap-2">
        <span className="font-mono text-xs font-semibold text-cyan-400 truncate">
          {event.vehicle_id}
        </span>
        <span className="text-[10px] font-mono text-telemetrix-muted whitespace-nowrap flex-shrink-0">
          {relativeTime(event.timestamp_utc)}
        </span>
      </div>

      {/* Row 2: metric + value */}
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] text-slate-400 font-mono truncate">
          {formatMetricName(event.metric_name)}
        </span>
        <span
          className={clsx(
            'text-[11px] font-mono font-bold tabular-nums flex-shrink-0',
            isCritical ? 'text-telemetrix-red' : 'text-telemetrix-amber'
          )}
        >
          {formatValue(event.current_value, event.metric_name)}
        </span>
      </div>

      {/* Row 3: badges */}
      <div className="flex items-center gap-1.5 flex-wrap">
        <span
          className={clsx(
            'px-1.5 py-0.5 rounded text-[9px] font-mono font-semibold uppercase tracking-wider',
            isCritical
              ? 'bg-red-950/60 text-telemetrix-red border border-telemetrix-red/30'
              : 'bg-amber-950/60 text-telemetrix-amber border border-telemetrix-amber/30'
          )}
        >
          {event.severity}
        </span>
        <span className="px-1.5 py-0.5 rounded text-[9px] font-mono text-slate-400 bg-slate-700/50 border border-telemetrix-border uppercase tracking-wider">
          {event.anomaly_type}
        </span>
        {event.z_score !== undefined && (
          <span className="text-[9px] font-mono text-telemetrix-muted ml-auto">
            z={event.z_score.toFixed(2)}
          </span>
        )}
      </div>
    </div>
  );
}

/**
 * Scrollable live feed of the last 100 anomaly events, newest at top.
 * New items slide in with a CSS animation.
 */
export function AnomalyFeed({ anomalies }: AnomalyFeedProps) {
  const newestIdRef = useRef<string>('');
  const safeAnomalies = (anomalies || []).filter(
    (event): event is AnomalyEvent =>
      Boolean(event && typeof event === 'object' && event.vehicle_id)
  );

  const latestId =
    safeAnomalies.length > 0
      ? `${safeAnomalies[0].vehicle_id}-${safeAnomalies[0].timestamp_utc}`
      : '';

  const isNew = latestId !== newestIdRef.current;
  if (isNew) newestIdRef.current = latestId;

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="flex items-center justify-between px-3 py-2 border-b border-telemetrix-border bg-telemetrix-surface flex-shrink-0">
        <span className="text-xs font-mono text-telemetrix-muted uppercase tracking-widest">
          Anomaly Feed
        </span>
        <span className="text-xs font-mono text-telemetrix-muted tabular-nums">
          {safeAnomalies.length}/100
        </span>
      </div>

      {/* Scrollable list */}
      <div className="flex-1 overflow-y-auto min-h-0">
        {safeAnomalies.length === 0 ? (
          <div className="flex items-center justify-center h-full text-telemetrix-muted text-xs font-mono">
            No anomalies detected
          </div>
        ) : (
          safeAnomalies.map((event, idx) => (
            <AnomalyItem
              key={`${event.vehicle_id}-${event.timestamp_utc}-${idx}`}
              event={event}
              isNew={idx === 0 && isNew}
            />
          ))
        )}
      </div>
    </div>
  );
}
