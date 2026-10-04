// ─────────────────────────────────────────────────────────────────────────────
// Telemetrix – Core telemetry type definitions
// ─────────────────────────────────────────────────────────────────────────────

/** System-wide metrics overview returned by GET /api/v1/metrics/overview */
export interface MetricsOverview {
  total_events: number;
  events_last_hour: number;
  anomalies_last_hour: number;
  avg_throughput_per_second: number;
  active_vehicles: number;
  p50_latency_ms: number;
  p99_latency_ms: number;
}

/** One time-series data point for a single vehicle's sensor metrics */
export interface VehicleMetricPoint {
  timestamp_utc: string;        // ISO-8601
  speed_kmh: number;
  engine_temp_c: number;
  battery_soc_pct: number;
  tire_pressure_bar: number;
  vibration_hz: number;
  is_anomaly: boolean;
  anomaly_type: string | null;
}

/** Anomaly event emitted by the stream processor */
export interface AnomalyEvent {
  vehicle_id: string;
  timestamp_utc: string;        // ISO-8601
  metric_name: string;
  current_value: number;
  z_score: number;
  severity: 'WARNING' | 'CRITICAL';
  anomaly_type: string;
}

/** Fleet-wide throughput snapshot emitted every second */
export interface FleetThroughput {
  timestamp_utc: string;        // ISO-8601
  events_per_second: number;
  anomaly_count: number;
}

/** Discriminated union for all WebSocket message types */
export type WsMessage =
  | { type: 'anomaly'; payload: AnomalyEvent }
  | { type: 'throughput'; payload: FleetThroughput }
  | { type: 'ping'; payload: null };

/** Vehicle summary entry for fleet table */
export interface Vehicle {
  vehicle_id: string;
  last_seen: string;            // ISO-8601
  event_count: number;
}
