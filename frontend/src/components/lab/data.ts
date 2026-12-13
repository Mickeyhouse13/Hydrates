/** Readings of the Lab Controller channels, live or from the selected saved run. */
import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import type { LabRun } from '../../types/runControl';
import { get } from '../../utils/api';

export interface Reading { value: number | null; quality: string; collected_unix_s: number | null }
export interface LabHistory {
  now: number;
  run: string | null;
  /** c: when each requested channel was read (useLabData's times), only for valid readings. */
  points: { t: number; v: Record<string, number | null>; c?: Record<string, number | null> }[];
  latest: Record<string, Reading | undefined>;
  last_valid: Record<string, { value: number; collected_unix_s: number | null } | undefined>;
  /** Saved run only: the source and instruments captured when the run was created (instruments null for older runs). */
  recorded?: LabRecorded | null;
}
export interface LabRecorded { run_id: string; source_mode: string | null; source_label: string | null; captured_utc: string | null; instruments: Partial<Instruments> | null }
/** connected is false once the controller's feed has gone quiet (stale); simulated = the controller's simulated instrument. */
export interface Instrument {
  connected?: boolean; identity?: string; port?: string; details?: Record<string, string>; simulated?: boolean; stale?: boolean;
  /** Stage purge controller only: where each probe is (s1, s2, s3, air, room, flow), as the operator recorded it. */
  probes?: Record<string, string>;
}
/** interlock: the Lab Controller's software interlock, described like an instrument (absent in older runs). */
export type Instruments = Record<'temperature' | 'pump' | 'flow' | 'purge', Instrument | undefined> & { interlock?: Instrument };

const WINDOW_KEY = 'mh100.labWindow';
export const WINDOWS = [{ value: '300', label: '5 min' }, { value: '900', label: '15 min' }, { value: '3600', label: '60 min' }];

/** The time window is shared by the monitor pages and survives page changes. A link's `?win=` (seconds) sets it. */
export function useLabWindow(): [number, (s: number) => void] {
  const [sp, setSp] = useSearchParams();
  const fromLink = Number(sp.get('win'));
  const [stored, setSeconds] = useState(() => Number(sessionStorage.getItem(WINDOW_KEY)) || 900);
  const seconds = fromLink > 0 && fromLink <= 18000 ? fromLink : stored;
  return [seconds, (s) => {
    sessionStorage.setItem(WINDOW_KEY, String(s)); setSeconds(s);
    if (sp.has('win')) { const p = new URLSearchParams(sp); p.delete('win'); setSp(p, { replace: true }); }
  }];
}

const VIEW_KEY = 'mh100.labView';

/** A link to a monitor page that opens the same run, window and moment: `run` (a saved run), `win` (live window, s), `at` (unix s). */
export function labLink(path: string, ctx: { run?: string | null; win?: number | null; at?: number | null }) {
  const p = new URLSearchParams();
  if (ctx.run) p.set('run', ctx.run);
  else if (ctx.win) p.set('win', String(ctx.win));
  if (ctx.at) p.set('at', String(Math.round(ctx.at * 1000) / 1000));
  const q = p.toString();
  return q ? `${path}?${q}` : path;
}

/** The smallest live window that still shows a moment `ageS` seconds ago (null when it is older than the longest). */
export function windowFor(ageS: number): number | null {
  const fit = WINDOWS.map((w) => Number(w.value)).find((w) => w >= ageS + 30);
  return fit ?? null;
}

/** Live by default; the selected finished run is shown only when the operator asks for it, and that choice is kept.
 * A link's `?run=<id>` opens that run's record directly, and `?at=<unix s>` marks one moment on the charts. */
/** times: channels whose per-point collection time the page needs (a cursor that says when each reading was taken). */
export function useLabData(seconds: number, run: LabRun | null, times: string[] = []) {
  const timesKey = times.join(',');
  const [sp, setSp] = useSearchParams();
  const linkedRun = sp.get('run');
  const at = Number(sp.get('at')) || null;
  const finishedId = linkedRun ?? (run && (run.status === 'ended' || run.status === 'interrupted') && run.source.mode === 'LAB_CONTROLLER' ? run.run_id : null);
  const [view, setView] = useState(() => sessionStorage.getItem(VIEW_KEY) ?? 'live');
  const showView = (v: string) => {
    if (v === 'live' && linkedRun) {
      const p = new URLSearchParams(sp);
      p.delete('run'); p.delete('at');
      setSp(p, { replace: true });
    }
    sessionStorage.setItem(VIEW_KEY, v); setView(v);
  };
  const savedId = linkedRun ?? (view === 'saved' ? finishedId : null);
  const [history, setHistory] = useState<LabHistory | null>(null);
  const [instruments, setInstruments] = useState<Instruments | null>(null);
  const [offline, setOffline] = useState(false);

  useEffect(() => {
    let alive = true;
    const read = () => {
      const query: Record<string, string | number> = { ...(savedId ? { run: savedId } : { seconds }), ...(timesKey ? { times: timesKey } : {}) };
      Promise.all([get<LabHistory>('/api/lab/history', query), get<{ instruments: Instruments }>('/api/lab/instruments')])
        .then(([h, i]) => { if (alive) { setHistory(h); setInstruments(i.instruments); setOffline(false); } })
        .catch(() => { if (alive) setOffline(true); });
    };
    read();
    const id = savedId ? undefined : setInterval(read, 1000);
    return () => { alive = false; clearInterval(id); };
  }, [seconds, savedId, timesKey]);

  // A saved run shows what recorded it, never the instruments connected now. Older runs without a snapshot show none.
  const shown: Instruments | null = savedId
    ? (history?.run === savedId ? { temperature: undefined, pump: undefined, flow: undefined, purge: undefined, ...(history.recorded?.instruments ?? {}) } : null)
    : instruments;
  return { history, instruments: shown, savedId, offline, finishedId, showView, at, recorded: savedId && history?.run === savedId ? history.recorded ?? null : null };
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
