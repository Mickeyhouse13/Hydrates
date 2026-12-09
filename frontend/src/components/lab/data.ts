/** Readings of the Lab Controller channels, live or from the selected saved run. */
import { useEffect, useState } from 'react';
import type { LabRun } from '../../types/runControl';
import { get } from '../../utils/api';

export interface Reading { value: number | null; quality: string; collected_unix_s: number | null }
export interface LabHistory {
  now: number;
  run: string | null;
  points: { t: number; v: Record<string, number | null> }[];
  latest: Record<string, Reading | undefined>;
  last_valid: Record<string, { value: number; collected_unix_s: number | null } | undefined>;
}
/** connected is false once the controller's feed has gone quiet (stale); simulated = the controller's simulated instrument. */
export interface Instrument {
  connected?: boolean; identity?: string; port?: string; details?: Record<string, string>; simulated?: boolean; stale?: boolean;
}
export type Instruments = Record<'temperature' | 'pump' | 'flow', Instrument | undefined>;

const WINDOW_KEY = 'mh100.labWindow';
export const WINDOWS = [{ value: '300', label: '5 min' }, { value: '900', label: '15 min' }, { value: '3600', label: '60 min' }];

/** The time window is shared by the monitor pages and survives page changes. */
export function useLabWindow(): [number, (s: number) => void] {
  const [seconds, setSeconds] = useState(() => Number(sessionStorage.getItem(WINDOW_KEY)) || 900);
  return [seconds, (s) => { sessionStorage.setItem(WINDOW_KEY, String(s)); setSeconds(s); }];
}

const VIEW_KEY = 'mh100.labView';

/** Live by default; the selected finished run is shown only when the operator asks for it, and that choice is kept. */
export function useLabData(seconds: number, run: LabRun | null) {
  const finishedId = run && (run.status === 'ended' || run.status === 'interrupted') && run.source.mode === 'LAB_CONTROLLER' ? run.run_id : null;
  const [view, setView] = useState(() => sessionStorage.getItem(VIEW_KEY) ?? 'live');
  const showView = (v: string) => { sessionStorage.setItem(VIEW_KEY, v); setView(v); };
  const savedId = view === 'saved' ? finishedId : null;
  const [history, setHistory] = useState<LabHistory | null>(null);
  const [instruments, setInstruments] = useState<Instruments | null>(null);
  const [offline, setOffline] = useState(false);

  useEffect(() => {
    let alive = true;
    const read = () => {
      const query: Record<string, string | number> = savedId ? { run: savedId } : { seconds };
      Promise.all([get<LabHistory>('/api/lab/history', query), get<{ instruments: Instruments }>('/api/lab/instruments')])
        .then(([h, i]) => { if (alive) { setHistory(h); setInstruments(i.instruments); setOffline(false); } })
        .catch(() => { if (alive) setOffline(true); });
    };
    read();
    const id = savedId ? undefined : setInterval(read, 1000);
    return () => { alive = false; clearInterval(id); };
  }, [seconds, savedId]);

  return { history, instruments, savedId, offline, finishedId, showView };
}

export const clock = (unix: number | null | undefined) => (unix ? new Date(unix * 1000).toLocaleTimeString() : '—');

/** What to print for one channel. A stale or missing reading never looks current: it shows a dash and when it was last valid. */
export function readout(history: LabHistory | null, channel: string, offline = false) {
  const latest = history?.latest[channel];
  const lastValid = history?.last_valid[channel];
  const live = !offline && latest?.quality === 'ok' && latest.value !== null;
  const state = live ? 'ok' : latest?.quality === 'stale' || offline ? 'stale' : 'unavailable';
  const note = live ? null : lastValid ? `${state === 'stale' ? 'Stale' : 'Unavailable'} · last valid ${clock(lastValid.collected_unix_s)}` : 'Unavailable · no valid reading yet';
  return { value: live ? latest!.value : null, state, note, collected: lastValid?.collected_unix_s ?? null };
}

export const series = (history: LabHistory | null, channel: string) => history?.points.map((p) => p.v[channel] ?? null) ?? [];
