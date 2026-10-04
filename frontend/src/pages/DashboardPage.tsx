import { useWebSocket } from '../hooks/useWebSocket';
import { useMetrics } from '../hooks/useMetrics';
import { Header } from '../components/layout/Header';
import { MetricsBar } from '../components/dashboard/MetricsBar';
import { ThroughputGauge } from '../components/dashboard/ThroughputGauge';
import { ThroughputChart } from '../components/dashboard/ThroughputChart';
import { AnomalyFeed } from '../components/dashboard/AnomalyFeed';

function getWsUrl(): string {
  if (typeof window === 'undefined') {
    return 'ws://localhost:8001/api/v1/ws/live';
  }
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  // If running in standalone vite dev mode on an unproxied port, connect directly to gateway
  if (window.location.port !== '3001' && window.location.port !== '80' && window.location.port !== '') {
    return `${proto}//${window.location.hostname}:8001/api/v1/ws/live`;
  }
  // When accessed via Nginx (port 3001 or 80), proxy pass connects directly
  return `${proto}//${window.location.host}/api/v1/ws/live`;
}

/**
 * Main dashboard page — live throughput gauge, chart, and anomaly feed.
 */
export function DashboardPage() {
  const { anomalies, throughput, isConnected } = useWebSocket(getWsUrl());
  const { metrics, isLoading } = useMetrics();

  const safeThroughput = Array.isArray(throughput) ? throughput : [];
  const latestPoint = safeThroughput.length > 0 ? safeThroughput[safeThroughput.length - 1] : null;
  const latestEps =
    typeof latestPoint?.events_per_second === 'number' && !isNaN(latestPoint.events_per_second)
      ? latestPoint.events_per_second
      : typeof metrics?.avg_throughput_per_second === 'number' && !isNaN(metrics.avg_throughput_per_second)
      ? metrics.avg_throughput_per_second
      : 0;

  return (
    <div className="flex flex-col h-full min-h-0">
      <Header isConnected={isConnected} />
      <MetricsBar metrics={metrics} isLoading={isLoading} />

      {/* Main content grid */}
      <div className="flex flex-1 min-h-0 overflow-hidden">
        {/* Left 2/3 — gauge + chart */}
        <div className="flex flex-col flex-1 min-w-0 min-h-0 p-4 gap-4 overflow-hidden">
          {/* Gauge section */}
          <div className="flex flex-col items-center justify-center bg-telemetrix-surface rounded-lg border border-telemetrix-border p-4 flex-shrink-0">
            <p className="text-[10px] font-mono text-telemetrix-muted uppercase tracking-widest mb-2">
              Fleet Throughput
            </p>
            <ThroughputGauge eventsPerSecond={latestEps} />
          </div>

          {/* Chart section */}
          <div className="flex flex-col flex-1 min-h-0 bg-telemetrix-surface rounded-lg border border-telemetrix-border p-4">
            <p className="text-[10px] font-mono text-telemetrix-muted uppercase tracking-widest mb-3 flex-shrink-0">
              60-Second Throughput Window
            </p>
            <div className="flex-1 min-h-0">
              <ThroughputChart data={throughput} />
            </div>
          </div>
        </div>

        {/* Right 1/3 — anomaly feed */}
        <div className="flex flex-col w-80 flex-shrink-0 border-l border-telemetrix-border min-h-0 bg-telemetrix-surface overflow-hidden">
          <AnomalyFeed anomalies={anomalies} />
        </div>
      </div>
    </div>
  );
}
