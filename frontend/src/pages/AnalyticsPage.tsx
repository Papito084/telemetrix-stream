import { useState, useEffect, useMemo } from 'react';
import { RefreshCw, Database, Activity, Cpu, HardDrive, Zap, ShieldAlert, BarChart2 } from 'lucide-react';
import clsx from 'clsx';
import type { MetricsOverview, FleetThroughput } from '../types/telemetry';
import { StatCard } from '../components/common/StatCard';

function fmt(n?: number): string {
  if (n === undefined || n === null || !Number.isFinite(n)) return '0';
  return n.toLocaleString();
}

/**
 * AnalyticsPage — Detailed OLAP analytics and stream architecture performance overview.
 * Consumes GET /api/v1/metrics/overview and GET /api/v1/metrics/throughput?minutes=10.
 */
export function AnalyticsPage() {
  const [overview, setOverview] = useState<MetricsOverview | null>(null);
  const [throughputHistory, setThroughputHistory] = useState<FleetThroughput[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<Date>(new Date());

  async function loadData() {
    setIsLoading(true);
    try {
      const [overviewRes, throughputRes] = await Promise.all([
        fetch('/api/v1/metrics/overview'),
        fetch('/api/v1/metrics/throughput?minutes=10'),
      ]);

      if (!overviewRes.ok) throw new Error(`Overview HTTP ${overviewRes.status}`);
      const ovData: MetricsOverview = await overviewRes.json();
      setOverview(ovData);

      if (throughputRes.ok) {
        const tpData = await throughputRes.json();
        setThroughputHistory(Array.isArray(tpData) ? tpData : []);
      }

      setError(null);
      setLastUpdated(new Date());
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load analytics');
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    void loadData();
    const interval = setInterval(() => void loadData(), 10_000);
    return () => clearInterval(interval);
  }, []);

  const anomalyRate = useMemo(() => {
    if (!overview || !overview.events_last_hour || overview.events_last_hour <= 0) return '0.00%';
    const pct = (overview.anomalies_last_hour / overview.events_last_hour) * 100;
    return `${pct.toFixed(2)}%`;
  }, [overview]);

  const recentAvgEps = useMemo(() => {
    if (!throughputHistory.length) return overview?.avg_throughput_per_second ?? 0;
    const sum = throughputHistory.reduce((acc, p) => acc + (p.events_per_second || 0), 0);
    return Math.round(sum / throughputHistory.length);
  }, [throughputHistory, overview]);

  const peakEps = useMemo(() => {
    if (!throughputHistory.length) return Math.round(overview?.avg_throughput_per_second ?? 0);
    return Math.max(...throughputHistory.map(p => p.events_per_second || 0));
  }, [throughputHistory, overview]);

  return (
    <div className="flex flex-col flex-1 min-w-0 min-h-0 p-6 gap-6 overflow-y-auto">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 flex-shrink-0">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-lg font-bold text-slate-100 tracking-wide">Fleet Analytics & OLAP Metrics</h1>
            <span className="px-2 py-0.5 text-[10px] font-mono bg-cyan-950/60 text-telemetrix-cyan border border-telemetrix-cyan/30 rounded">
              ClickHouse MergeTree
            </span>
          </div>
          <p className="text-xs font-mono text-telemetrix-muted mt-0.5">
            Aggregated real-time metrics, streaming percentiles & telemetry ingestion efficiency · Last sync: {lastUpdated.toLocaleTimeString()}
          </p>
        </div>

        <button
          onClick={() => void loadData()}
          disabled={isLoading}
          className="flex items-center gap-1.5 px-3 py-1.5 bg-slate-800 hover:bg-slate-700 text-slate-200 border border-telemetrix-border rounded text-xs font-mono transition-colors disabled:opacity-50 self-start sm:self-auto"
        >
          <RefreshCw size={13} className={clsx(isLoading && 'animate-spin text-telemetrix-cyan')} />
          Refresh Metrics
        </button>
      </div>

      {/* Error state */}
      {error && (
        <div className="px-4 py-3 bg-red-950/40 border border-telemetrix-red/30 rounded-lg text-xs font-mono text-telemetrix-red flex-shrink-0">
          {error}
        </div>
      )}

      {/* KPI Cards Grid */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
        <StatCard
          title="Total Events"
          value={fmt(overview?.total_events)}
          icon={<Database size={16} />}
        />
        <StatCard
          title="Events / 1h"
          value={fmt(overview?.events_last_hour)}
          icon={<Activity size={16} />}
        />
        <StatCard
          title="Avg Throughput"
          value={fmt(Math.round(overview?.avg_throughput_per_second ?? 0))}
          unit="eps"
          icon={<Zap size={16} />}
          valueClassName="text-telemetrix-cyan"
        />
        <StatCard
          title="Active Fleet"
          value={fmt(overview?.active_vehicles)}
          unit="dev"
          icon={<Cpu size={16} />}
          valueClassName="text-telemetrix-emerald"
        />
        <StatCard
          title="Anomalies / 1h"
          value={fmt(overview?.anomalies_last_hour)}
          icon={<ShieldAlert size={16} />}
          valueClassName="text-telemetrix-amber"
        />
        <StatCard
          title="Anomaly Rate"
          value={anomalyRate}
          icon={<BarChart2 size={16} />}
          valueClassName="text-telemetrix-red"
        />
      </div>

      {/* Latency & Processing Performance */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {/* Latency Box */}
        <div className="p-5 bg-telemetrix-surface border border-telemetrix-border rounded-lg flex flex-col gap-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Activity size={16} className="text-telemetrix-cyan" />
              <h3 className="text-xs font-mono font-bold uppercase tracking-wider text-slate-200">
                End-to-End Stream Latency
              </h3>
            </div>
            <span className="text-[10px] font-mono text-telemetrix-muted">1-Hour Quantile</span>
          </div>

          <div className="grid grid-cols-2 gap-4 pt-2">
            <div className="p-4 bg-slate-900/80 border border-telemetrix-border rounded-lg">
              <span className="text-[10px] font-mono uppercase text-telemetrix-muted">Median Latency (p50)</span>
              <div className="text-2xl font-mono font-bold text-telemetrix-emerald mt-1">
                {overview ? overview.p50_latency_ms.toFixed(1) : '—'} <span className="text-xs text-slate-400">ms</span>
              </div>
              <p className="text-[10px] text-telemetrix-muted mt-1">Normal broker-to-storage pipeline</p>
            </div>

            <div className="p-4 bg-slate-900/80 border border-telemetrix-border rounded-lg">
              <span className="text-[10px] font-mono uppercase text-telemetrix-muted">Tail Latency (p99)</span>
              <div className="text-2xl font-mono font-bold text-telemetrix-amber mt-1">
                {overview ? overview.p99_latency_ms.toFixed(1) : '—'} <span className="text-xs text-slate-400">ms</span>
              </div>
              <p className="text-[10px] text-telemetrix-muted mt-1">SLA threshold: &lt; 250ms</p>
            </div>
          </div>
        </div>

        {/* Throughput Profile */}
        <div className="p-5 bg-telemetrix-surface border border-telemetrix-border rounded-lg flex flex-col gap-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Zap size={16} className="text-telemetrix-amber" />
              <h3 className="text-xs font-mono font-bold uppercase tracking-wider text-slate-200">
                Throughput Dynamics
              </h3>
            </div>
            <span className="text-[10px] font-mono text-telemetrix-muted">Last 10 Minutes</span>
          </div>

          <div className="grid grid-cols-2 gap-4 pt-2">
            <div className="p-4 bg-slate-900/80 border border-telemetrix-border rounded-lg">
              <span className="text-[10px] font-mono uppercase text-telemetrix-muted">Window Average EPS</span>
              <div className="text-2xl font-mono font-bold text-telemetrix-cyan mt-1">
                {fmt(recentAvgEps)} <span className="text-xs text-slate-400">evt/s</span>
              </div>
              <p className="text-[10px] text-telemetrix-muted mt-1">Across 10m sliding buckets</p>
            </div>

            <div className="p-4 bg-slate-900/80 border border-telemetrix-border rounded-lg">
              <span className="text-[10px] font-mono uppercase text-telemetrix-muted">Peak Throughput</span>
              <div className="text-2xl font-mono font-bold text-slate-100 mt-1">
                {fmt(peakEps)} <span className="text-xs text-slate-400">evt/s</span>
              </div>
              <p className="text-[10px] text-telemetrix-muted mt-1">Recorded stress spike</p>
            </div>
          </div>
        </div>
      </div>

      {/* Distributed Architecture Status */}
      <div className="p-5 bg-telemetrix-surface border border-telemetrix-border rounded-lg flex flex-col gap-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <HardDrive size={16} className="text-telemetrix-emerald" />
            <h3 className="text-xs font-mono font-bold uppercase tracking-wider text-slate-200">
              Distributed System Components
            </h3>
          </div>
          <span className="text-[10px] font-mono text-telemetrix-emerald bg-emerald-950/50 border border-telemetrix-emerald/30 px-2 py-0.5 rounded">
            ALL SYSTEMS OPERATIONAL
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="p-4 bg-slate-900 border border-telemetrix-border rounded-lg">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-mono font-semibold text-slate-200">1. Ingestion Broker</span>
              <span className="text-[10px] font-mono text-telemetrix-emerald">Online</span>
            </div>
            <p className="text-xs font-mono text-telemetrix-muted mb-2">Redpanda (Kafka API v3)</p>
            <ul className="text-[11px] font-mono text-slate-400 space-y-1">
              <li>• Topic: <span className="text-slate-200">telemetry.raw</span> (6 partitions)</li>
              <li>• Alerts: <span className="text-slate-200">telemetry.anomalies</span></li>
              <li>• Protocol: High-throughput SASL/PLAINTEXT</li>
            </ul>
          </div>

          <div className="p-4 bg-slate-900 border border-telemetrix-border rounded-lg">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-mono font-semibold text-slate-200">2. Stream Processor</span>
              <span className="text-[10px] font-mono text-telemetrix-emerald">Active</span>
            </div>
            <p className="text-xs font-mono text-telemetrix-muted mb-2">Python 3.12 Sliding Window Engine</p>
            <ul className="text-[11px] font-mono text-slate-400 space-y-1">
              <li>• Window Size: <span className="text-slate-200">30 seconds sliding</span></li>
              <li>• Detector: <span className="text-slate-200">Dynamic Z-Score (|z| &gt; 3.0)</span></li>
              <li>• Batch Buffer: <span className="text-slate-200">500ms / 1,000 events</span></li>
            </ul>
          </div>

          <div className="p-4 bg-slate-900 border border-telemetrix-border rounded-lg">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-mono font-semibold text-slate-200">3. OLAP Storage</span>
              <span className="text-[10px] font-mono text-telemetrix-emerald">Healthy</span>
            </div>
            <p className="text-xs font-mono text-telemetrix-muted mb-2">ClickHouse 24.3 Columnar Engine</p>
            <ul className="text-[11px] font-mono text-slate-400 space-y-1">
              <li>• Engine: <span className="text-slate-200">MergeTree</span></li>
              <li>• Partition: <span className="text-slate-200">toYYYYMM(timestamp_utc)</span></li>
              <li>• MV: <span className="text-slate-200">v_fleet_throughput</span> (Summing)</li>
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
}
