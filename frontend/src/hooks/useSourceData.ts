/** Shared normalized data path: the active Instrument Setup configuration and its samples.
 *
 * - SIMULATION: samples arrive on the existing WebSocket and are accepted only when their config revision is the
 *   active one (a late frame from an older revision is discarded). The backlog is fetched over REST on load and on
 *   every reconnect, so a dropped stream resumes without a gap.
 * - CSV_IMPORT: a finite historical series fetched over REST. It does not depend on the WebSocket at all.
 *
 * Source status (data availability) is derived from samples, never from socket state alone. */
import { useCallback, useEffect, useRef, useState } from 'react';
import type { TelemetryFrame } from '../types';
import type { ActiveConfig, NormalizedSample, SourceMode, SourceStatus, Transport } from '../types/setup';
import { setupApi } from '../utils/setupApi';

const FRESH_MS = 5000;
const MAX_STREAM_SAMPLES = 3000;
const CSV_LIMIT = 100000;

export interface SourceData {
  /** false until the first answer from /api/setup/active (or its failure) */
  initialized: boolean;
  status: SourceStatus;
  mode: SourceMode | null;
  revision: number | null;
  filename: string | null;
  active: ActiveConfig | null;
  samples: NormalizedSample[];
  latest: NormalizedSample | null;
  complete: boolean;
  error: string | null;
  lastArrivalMs: number | null;
  reload: () => Promise<void>;
}

export function useSourceData(frames: TelemetryFrame[], transport: Transport): SourceData {
  const [initialized, setInitialized] = useState(false);
  const [active, setActive] = useState<ActiveConfig | null>(null);
  const [samples, setSamples] = useState<NormalizedSample[]>([]);
  const [complete, setComplete] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastArrivalMs, setLastArrivalMs] = useState<number | null>(null);
  const [nowMs, setNowMs] = useState(() => Date.now());
  const activeRev = useRef<number | null>(null);
  const reloadSeq = useRef(0);

  const reload = useCallback(async () => {
    const mine = ++reloadSeq.current;
    setLoading(true);
    try {
      const a = await setupApi.active();
      if (mine !== reloadSeq.current) return;
      const changed = (a?.revision ?? null) !== activeRev.current;
      activeRev.current = a?.revision ?? null;
      setActive(a);
      if (!a) {
        setSamples([]); setComplete(false); setLastArrivalMs(null); setError(null);
      } else {
        const r = await setupApi.samples(a.mode === 'CSV_IMPORT' ? CSV_LIMIT : 600);
        if (mine !== reloadSeq.current) return;
        // only ever keep samples that belong to the active revision
        const rows = r.samples.filter((s) => s.config_revision === a.revision);
        if (changed || a.mode === 'CSV_IMPORT') setSamples(rows);
        else setSamples((cur) => mergeByElapsed(cur, rows));
        setComplete(r.complete);
        if (changed) setLastArrivalMs(rows.length && a.mode === 'SIMULATION' ? Date.now() : null);
        setError(null);
      }
    } catch (e) {
      if (mine === reloadSeq.current) setError(e instanceof Error ? e.message : 'Could not load the source');
    } finally {
      if (mine === reloadSeq.current) { setLoading(false); setInitialized(true); }
    }
  }, []);

  // The first load and the resync (backlog + active revision) whenever the stream (re)connects start on the next tick,
  // not synchronously inside the effect.
  useEffect(() => { const id = setTimeout(() => void reload(), 0); return () => clearTimeout(id); }, [reload]);
  useEffect(() => {
    if (transport !== 'connected') return;
    const id = setTimeout(() => void reload(), 0);
    return () => clearTimeout(id);
  }, [transport, reload]);

  const last = frames.length ? frames[frames.length - 1] : null;
  // Lab Controller frames carry no T/P series: an OK reading on the stream is what "receiving" means there.
  useEffect(() => {
    if (last?.source_mode !== 'LAB_CONTROLLER' || !Object.values(last.values).some((v) => v.quality === 'ok')) return;
    const id = setTimeout(() => setLastArrivalMs(Date.now()), 0);
    return () => clearTimeout(id);
  }, [last]);

  useEffect(() => {
    const n = last?.normalized;
    if (!n || n.source_mode !== 'SIMULATION') return;
    if (last.config_revision == null) return;
    // A NEWER revision on the stream means the active source was changed elsewhere (another tab, another client):
    // resync instead of silently showing the old one. An OLDER revision is a late frame and is discarded.
    if (activeRev.current != null && last.config_revision > activeRev.current) { void reload(); return; }
    if (last.config_revision !== activeRev.current) return;
    setSamples((cur) => {
      if (cur.length && cur[cur.length - 1].elapsed_s === n.elapsed_s) return cur;
      const next = [...cur, n];
      return next.length > MAX_STREAM_SAMPLES ? next.slice(-MAX_STREAM_SAMPLES) : next;
    });
    setLastArrivalMs(Date.now());
  }, [last, reload]);

  // re-evaluate freshness once a second
  useEffect(() => {
    const id = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);

  const now = nowMs;
  const fresh = lastArrivalMs !== null && now - lastArrivalMs < FRESH_MS;
  let status: SourceStatus;
  if (error && !active) status = 'error';
  else if (!initialized || (loading && !active && !error)) status = 'loading';
  else if (!active) status = 'no-source';
  else if (active.mode === 'CSV_IMPORT') status = loading && samples.length === 0 ? 'loading' : error ? 'error' : 'loaded';
  else if (fresh) status = 'receiving';
  else status = transport === 'connected' ? 'waiting' : 'stalled';

  return {
    initialized, status, mode: active?.mode ?? null, revision: active?.revision ?? null,
    filename: active?.config.source.filename ?? null, active, samples,
    latest: samples.length ? samples[samples.length - 1] : null, complete, error, lastArrivalMs, reload,
  };
}

function mergeByElapsed(cur: NormalizedSample[], incoming: NormalizedSample[]): NormalizedSample[] {
  const seen = new Set(cur.map((s) => s.elapsed_s));
  const add = incoming.filter((s) => !seen.has(s.elapsed_s));
  if (!add.length) return cur;
  return [...cur, ...add].sort((a, b) => (a.elapsed_s ?? 0) - (b.elapsed_s ?? 0)).slice(-MAX_STREAM_SAMPLES);
}
