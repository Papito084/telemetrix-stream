import { useState, useMemo } from 'react';
import { ChevronUp, ChevronDown, ChevronsUpDown } from 'lucide-react';
import clsx from 'clsx';
import type { Vehicle } from '../../types/telemetry';

interface VehicleTableProps {
  vehicles: Vehicle[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}

type SortKey = 'vehicle_id' | 'last_seen' | 'event_count';
type SortDir = 'asc' | 'desc';

function relTime(iso?: string): string {
  if (!iso) return '—';
  const ts = new Date(iso).getTime();
  if (!Number.isFinite(ts)) return '—';
  const diff = Math.max(0, Math.floor((Date.now() - ts) / 1000));
  if (diff < 60) return `${diff}s ago`;
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  return `${Math.floor(diff / 3600)}h ago`;
}

function isOnline(iso?: string): boolean {
  if (!iso) return false;
  const ts = new Date(iso).getTime();
  if (!Number.isFinite(ts)) return false;
  return Date.now() - ts < 30_000; // seen in last 30s
}

function SortIcon({ col, sortKey, sortDir }: { col: SortKey; sortKey: SortKey; sortDir: SortDir }) {
  if (col !== sortKey) return <ChevronsUpDown size={12} className="text-telemetrix-muted" />;
  return sortDir === 'asc'
    ? <ChevronUp size={12} className="text-telemetrix-cyan" />
    : <ChevronDown size={12} className="text-telemetrix-cyan" />;
}

/**
 * Sortable vehicle fleet table with clickable rows.
 */
export function VehicleTable({ vehicles, selectedId, onSelect }: VehicleTableProps) {
  const [sortKey, setSortKey] = useState<SortKey>('last_seen');
  const [sortDir, setSortDir] = useState<SortDir>('desc');

  const sorted = useMemo(() => {
    const list = Array.isArray(vehicles) ? vehicles.filter(v => v && v.vehicle_id) : [];
    return list.sort((a, b) => {
      let cmp = 0;
      if (sortKey === 'vehicle_id') {
        cmp = (a.vehicle_id || '').localeCompare(b.vehicle_id || '');
      } else if (sortKey === 'last_seen') {
        const tA = new Date(a.last_seen || 0).getTime() || 0;
        const tB = new Date(b.last_seen || 0).getTime() || 0;
        cmp = tA - tB;
      } else {
        cmp = (a.event_count ?? 0) - (b.event_count ?? 0);
      }
      return sortDir === 'asc' ? cmp : -cmp;
    });
  }, [vehicles, sortKey, sortDir]);

  function handleSort(key: SortKey) {
    if (key === sortKey) {
      setSortDir(d => (d === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortKey(key);
      setSortDir('desc');
    }
  }

  const headers: { key: SortKey; label: string; align?: string }[] = [
    { key: 'vehicle_id', label: 'Vehicle ID' },
    { key: 'last_seen', label: 'Last Seen' },
    { key: 'event_count', label: 'Events', align: 'text-right' },
  ];

  return (
    <div className="overflow-auto rounded-lg border border-telemetrix-border">
      <table className="w-full text-xs font-mono border-collapse">
        <thead>
          <tr className="bg-telemetrix-surface border-b border-telemetrix-border">
            {headers.map(h => (
              <th
                key={h.key}
                onClick={() => handleSort(h.key)}
                className={clsx(
                  'px-4 py-3 text-left font-semibold uppercase tracking-widest',
                  'text-telemetrix-muted cursor-pointer select-none',
                  'hover:text-slate-300 transition-colors',
                  h.align
                )}
              >
                <span className="flex items-center gap-1">
                  {h.label}
                  <SortIcon col={h.key} sortKey={sortKey} sortDir={sortDir} />
                </span>
              </th>
            ))}
            <th className="px-4 py-3 text-left font-semibold uppercase tracking-widest text-telemetrix-muted">
              Status
            </th>
          </tr>
        </thead>
        <tbody>
          {sorted.map(v => {
            const online = isOnline(v.last_seen);
            const selected = v.vehicle_id === selectedId;
            return (
              <tr
                key={v.vehicle_id}
                onClick={() => onSelect(v.vehicle_id)}
                className={clsx(
                  'border-b border-telemetrix-border cursor-pointer',
                  'hover:bg-slate-800/60 transition-colors',
                  selected && 'bg-cyan-950/30 border-l-2 border-l-telemetrix-cyan'
                )}
              >
                <td className="px-4 py-3 text-cyan-400 font-semibold">{v.vehicle_id}</td>
                <td className="px-4 py-3 text-slate-400">{relTime(v.last_seen)}</td>
                <td className="px-4 py-3 text-right tabular-nums text-slate-300">
                  {v.event_count.toLocaleString()}
                </td>
                <td className="px-4 py-3">
                  <span
                    className={clsx(
                      'inline-flex items-center gap-1.5 px-2 py-0.5 rounded text-[9px] uppercase tracking-wider font-semibold border',
                      online
                        ? 'bg-emerald-950/50 text-telemetrix-emerald border-telemetrix-emerald/30'
                        : 'bg-slate-800/50 text-telemetrix-muted border-telemetrix-border'
                    )}
                  >
                    <span
                      className={clsx(
                        'w-1.5 h-1.5 rounded-full',
                        online ? 'bg-telemetrix-emerald animate-pulse-dot' : 'bg-telemetrix-muted'
                      )}
                    />
                    {online ? 'Online' : 'Offline'}
                  </span>
                </td>
              </tr>
            );
          })}
          {sorted.length === 0 && (
            <tr>
              <td colSpan={4} className="px-4 py-8 text-center text-telemetrix-muted">
                No vehicles found
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
