import { useEffect, useRef, useState, useCallback } from 'react';
import type { AnomalyEvent, FleetThroughput, WsMessage } from '../types/telemetry';

const MAX_ANOMALIES = 100;
const MAX_THROUGHPUT = 60;
const BASE_BACKOFF_MS = 1_000;
const MAX_BACKOFF_MS = 30_000;

interface UseWebSocketReturn {
  anomalies: AnomalyEvent[];
  throughput: FleetThroughput[];
  isConnected: boolean;
  lastMessage: WsMessage | null;
}

/**
 * Establishes a WebSocket connection to `url` and maintains it with
 * exponential-backoff reconnection. Returns the last 100 anomalies
 * (newest-first) and last 60 throughput snapshots.
 */
export function useWebSocket(url: string): UseWebSocketReturn {
  const [anomalies, setAnomalies] = useState<AnomalyEvent[]>([]);
  const [throughput, setThroughput] = useState<FleetThroughput[]>([]);
  const [isConnected, setIsConnected] = useState(false);
  const [lastMessage, setLastMessage] = useState<WsMessage | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const retryCountRef = useRef(0);
  const retryTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const unmountedRef = useRef(false);

  const connect = useCallback(() => {
    if (unmountedRef.current) return;

    const ws = new WebSocket(url);
    wsRef.current = ws;

    ws.onopen = () => {
      if (unmountedRef.current) { ws.close(); return; }
      setIsConnected(true);
      retryCountRef.current = 0;
    };

    ws.onmessage = (event: MessageEvent<string>) => {
      if (unmountedRef.current) return;
      let raw: any;
      try {
        raw = JSON.parse(event.data);
      } catch {
        return;
      }
      if (!raw || typeof raw !== 'object') return;
      setLastMessage(raw as WsMessage);

      if (raw.type === 'anomaly') {
        const item = (raw.payload ?? raw) as Record<string, any>;
        if (item && item.vehicle_id) {
          const anomaly: AnomalyEvent = {
            vehicle_id: String(item.vehicle_id),
            timestamp_utc: String(item.timestamp_utc || new Date().toISOString()),
            metric_name: String(item.metric_name || ''),
            current_value: Number(item.current_value ?? 0),
            z_score: Number(item.z_score ?? 0),
            severity: (item.severity === 'CRITICAL' ? 'CRITICAL' : 'WARNING') as 'WARNING' | 'CRITICAL',
            anomaly_type: String(item.anomaly_type || item.threshold_type || 'zscore'),
          };
          setAnomalies(prev => [anomaly, ...(prev || [])].slice(0, MAX_ANOMALIES));
        }
      } else if (raw.type === 'throughput') {
        const item = (raw.payload ?? raw) as Record<string, any>;
        if (item && (item.events_per_second !== undefined || item.ts !== undefined)) {
          const point: FleetThroughput = {
            timestamp_utc: String(item.timestamp_utc || item.ts || new Date().toISOString()),
            events_per_second: Number(item.events_per_second ?? item.events_count ?? 0),
            anomaly_count: Number(item.anomaly_count ?? 0),
          };
          setThroughput(prev => [...(prev || []), point].slice(-MAX_THROUGHPUT));
        }
      }
      // 'ping' messages are intentionally ignored
    };

    ws.onclose = () => {
      if (unmountedRef.current) return;
      setIsConnected(false);
      scheduleReconnect();
    };

    ws.onerror = () => {
      // onerror is always followed by onclose; let onclose handle reconnect
      ws.close();
    };
  }, [url]);

  const scheduleReconnect = useCallback(() => {
    if (unmountedRef.current) return;
    const backoff = Math.min(
      BASE_BACKOFF_MS * 2 ** retryCountRef.current,
      MAX_BACKOFF_MS
    );
    retryCountRef.current += 1;
    retryTimerRef.current = setTimeout(connect, backoff);
  }, [connect]);

  useEffect(() => {
    unmountedRef.current = false;
    connect();

    return () => {
      unmountedRef.current = true;
      if (retryTimerRef.current) clearTimeout(retryTimerRef.current);
      wsRef.current?.close();
    };
  }, [connect]);

  return { anomalies, throughput, isConnected, lastMessage };
}
