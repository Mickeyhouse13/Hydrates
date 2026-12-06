/** WebSocket hook: live telemetry frames with reconnection. */
import { useCallback, useEffect, useRef, useState } from 'react';
import type { Mode, TelemetryFrame } from '../types';
import type { Transport } from '../types/setup';

const WS_URL = `${window.location.protocol === 'https:' ? 'wss' : 'ws'}://${window.location.host}/ws/telemetry`;
const RECONNECT_MS = 2000;
const MAX_HISTORY = 600; // 5 min at 0.5 s

export function useTelemetry() {
  const [frame, setFrame] = useState<TelemetryFrame | null>(null);
  const [history, setHistory] = useState<TelemetryFrame[]>([]);
  const [connected, setConnected] = useState(false);
  const [transport, setTransport] = useState<Transport>('connecting');
  const [mode, setMode] = useState<Mode>('SIMULATION');
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectRef = useRef<ReturnType<typeof setTimeout>>(undefined);

  const connect = useCallback(function connectSocket() {
    if (wsRef.current?.readyState === WebSocket.OPEN) return;
    try {
      const ws = new WebSocket(WS_URL);
      wsRef.current = ws;

      ws.onopen = () => { setConnected(true); setTransport('connected'); };

      ws.onmessage = (ev) => {
        try {
          const f: TelemetryFrame = JSON.parse(ev.data);
          setFrame(f);
          setMode(f.mode);
          setHistory((h) => {
            const next = [...h, f];
            return next.length > MAX_HISTORY ? next.slice(-MAX_HISTORY) : next;
          });
        } catch { /* ignore malformed */ }
      };

      ws.onclose = () => {
        setConnected(false);
        setTransport('disconnected');
        reconnectRef.current = setTimeout(() => { setTransport('connecting'); connectSocket(); }, RECONNECT_MS);
      };

      ws.onerror = () => ws.close();
    } catch {
      setTransport('disconnected');
      reconnectRef.current = setTimeout(() => { setTransport('connecting'); connectSocket(); }, RECONNECT_MS);
    }
  }, []);

  useEffect(() => {
    const first = setTimeout(connect, 0);
    return () => {
      clearTimeout(first);
      clearTimeout(reconnectRef.current);
      wsRef.current?.close();
    };
  }, [connect]);

  return { frame, history, connected, transport, mode };
}
