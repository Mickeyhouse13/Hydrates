/** Live Monitoring model shared by Overview, P-T Trajectory, Thermal & Pressure and the portal.
 *
 * Three times are kept apart:
 *  - observation time: when the source says the sample was taken (a simulated sample's host clock, or an imported
 *    file's own timestamp). It is the x axis (`x`).
 *  - receive time: when this application received it (`recvMs`); an imported file has none.
 *  - plan time: the P-T plan clock, which is the operator's rehearsal clock and never an x axis of recorded data.
 * `x` is epoch seconds for imported data with source timestamps, otherwise seconds since the run started (or, with no
 * run, the source's own elapsed time). The same number is what the server validates annotations against. */
import type { NormalizedSample } from '../types/setup';
import type { LabRun } from '../types/runControl';
import type { PortalTelemetry } from '../types/portal';
import { runWindow } from './runWindow';

export type Basis = 'elapsed' | 'timestamp';

export interface MonPoint {
  x: number;
  tC: number | null;
  pBar: number | null;
  rev: number | null;
  /** observation instant in ms (absolute) when the source gives one */
  obsMs: number | null;
  recvMs: number | null;
  /** seconds since the start of the series/run (used against the P-T plan, which is a separate clock) */
  elapsedS: number | null;
  kind: string | null;
}

export interface Gap { fromX: number; toX: number; seconds: number }

export function pointsFromSamples(samples: NormalizedSample[], run: LabRun | null | undefined): { points: MonPoint[]; basis: Basis } {
  const w = runWindow(run);
  const startMs = run?.started_utc ? Date.parse(run.started_utc) : null;
  const hasTs = samples.some((s) => s.source_timestamp_utc);
  const basis: Basis = hasTs ? 'timestamp' : 'elapsed';
  const points: MonPoint[] = [];
  for (const s of samples) {
    let x: number | null;
    let obsMs: number | null = null;
    let runRel = false;
    if (s.source_timestamp_utc) { obsMs = Date.parse(s.source_timestamp_utc); x = Number.isFinite(obsMs) ? obsMs / 1000 : null; }
    else if (s.delivered_unix_s != null) {                                       // simulation: the host clock at sampling
      obsMs = s.delivered_unix_s * 1000;
      runRel = startMs !== null && !!w;
      x = runRel ? (obsMs - startMs!) / 1000 : (s.elapsed_s ?? null);
    } else x = s.elapsed_s ?? null;
    if (x === null || !Number.isFinite(x)) continue;
    points.push({ x, tC: s.rail_temperature_c, pBar: s.upstream_pressure_bar, rev: s.config_revision ?? null, obsMs,
      recvMs: s.delivered_unix_s != null ? s.delivered_unix_s * 1000 : null, elapsedS: runRel ? x : (s.elapsed_s ?? null), kind: s.kind ?? null });
  }
  return { points, basis };
}

export function pointsFromTelemetry(t: PortalTelemetry): { points: MonPoint[]; basis: Basis } {
  const basis: Basis = t.time_basis.kind === 'source_timestamp' ? 'timestamp' : 'elapsed';
  const startMs = t.window?.from_utc ? Date.parse(t.window.from_utc) : null;
  const points: MonPoint[] = [];
  for (const s of t.samples) {
    let x: number | null = null;
    let obsMs: number | null = null;
    if (basis === 'timestamp') { obsMs = s.source_timestamp_utc ? Date.parse(s.source_timestamp_utc) : NaN; x = Number.isFinite(obsMs) ? obsMs / 1000 : null; if (x === null) obsMs = null; }
    else { x = s.t_run_s ?? s.t_s; if (s.t_run_s != null && startMs !== null) obsMs = startMs + s.t_run_s * 1000; }
    if (x === null || !Number.isFinite(x)) continue;
    points.push({ x, tC: s.rail_temperature_c, pBar: s.upstream_pressure_bar, rev: t.bound_revision, obsMs,
      recvMs: t.source_mode === 'SIMULATION' ? obsMs : null, elapsedS: basis === 'elapsed' ? x : s.t_s, kind: s.kind });
  }
  return { points, basis };
}

/** Intervals with no samples: a spacing more than four times the typical one (and more than a second). */
export function detectGaps(points: MonPoint[]): Gap[] {
  if (points.length < 4) return [];
  const dx: number[] = [];
  for (let i = 1; i < points.length; i++) dx.push(points[i].x - points[i - 1].x);
  const sorted = [...dx].sort((a, b) => a - b);
  const med = sorted[Math.floor(sorted.length / 2)];
  const limit = Math.max(med * 4, 1);
  const out: Gap[] = [];
  dx.forEach((d, i) => { if (d > limit) out.push({ fromX: points[i].x, toX: points[i + 1].x, seconds: d }); });
  return out;
}

export function nearestIndex(points: MonPoint[], x: number): number {
  if (!points.length) return -1;
  let lo = 0, hi = points.length - 1;
  while (lo < hi) { const m = (lo + hi) >> 1; if (points[m].x < x) lo = m + 1; else hi = m; }
  return lo > 0 && Math.abs(points[lo - 1].x - x) <= Math.abs(points[lo].x - x) ? lo - 1 : lo;
}

export function formatX(x: number, basis: Basis): string {
  if (basis === 'timestamp') return new Date(x * 1000).toISOString().replace('.000Z', 'Z');
  const s = Math.max(0, x);
  return s >= 3600 ? `${(s / 3600).toFixed(2)} h` : s >= 120 ? `${(s / 60).toFixed(1)} min` : `${s.toFixed(1)} s`;
}

// --- URL state (kept in the address so it survives reload and travels between the pages) ---------------------------

export interface MonitorParams { run: string | null; basis: Basis | null; from: number | null; to: number | null; at: number | null; follow: boolean; only: boolean; note: number | null }

const num = (v: string | null) => { if (v === null || v === '') return null; const n = Number(v); return Number.isFinite(n) ? n : null; };

export function parseParams(sp: URLSearchParams): MonitorParams {
  const b = sp.get('basis');
  return { run: sp.get('run') || null, basis: b === 'timestamp' || b === 'elapsed' ? b : null, from: num(sp.get('from')), to: num(sp.get('to')),
    at: num(sp.get('at')),
    follow: sp.get('follow') !== null ? sp.get('follow') !== '0' : !(num(sp.get('from')) !== null && num(sp.get('to')) !== null), only: sp.get('only') !== '0', note: num(sp.get('note')) };
}

export function buildSearch(p: Partial<MonitorParams>): string {
  const q = new URLSearchParams();
  if (p.run) q.set('run', p.run);
  if (p.basis) q.set('basis', p.basis);
  if (p.from != null) q.set('from', String(+p.from.toFixed(3)));
  if (p.to != null) q.set('to', String(+p.to.toFixed(3)));
  if (p.at != null) q.set('at', String(+p.at.toFixed(3)));
  if (p.follow === false) q.set('follow', '0');
  if (p.only === false) q.set('only', '0');
  if (p.note != null) q.set('note', String(p.note));
  const s = q.toString();
  return s ? `?${s}` : '';
}

export const monitorLink = (path: string, p: Partial<MonitorParams>) => path + buildSearch(p);

// --- alerts on Overview -------------------------------------------------------------------------------------------

export interface MonitorAlert { id: string; level: 'info' | 'warning' | 'error'; title: string; detail: string; to: string }

export interface PlanSnapshot { runId: string | null; savedMs: number; elapsedMin: number; stepName: string; tolT: number; tolP: number;
  dT: number | null; dP: number | null; setT: number | null; setP: number | null; atX: number | null }

export interface AlertInput {
  run: LabRun | null;
  points: MonPoint[];
  basis: Basis;
  transport: 'connecting' | 'connected' | 'disconnected';
  sourceStatus: string;
  plan: PlanSnapshot | null;
  nowMs: number;
}

export function deriveAlerts(i: AlertInput): MonitorAlert[] {
  const out: MonitorAlert[] = [];
  const run = i.run;
  const key = run?.run_id ?? null;
  const first = i.points[0]?.x ?? null, last = i.points.at(-1)?.x ?? null;
  const whole = (path: string) => monitorLink(path, { run: key, basis: i.basis, from: first, to: last });
  if (run?.source.mismatch && run.status !== 'ended') {
    out.push({ id: 'mismatch', level: 'warning', title: 'Source differs from the run\'s bound revision',
      detail: `Run ${run.run_id} is bound to revision ${run.source.bound_revision}; revision ${run.source.active_revision ?? 'none'} is active. The run's own samples are shown, not the active source's.`, to: whole('/thermal') });
  }
  if (run?.started_utc && i.points.length === 0) {
    out.push({ id: 'no-samples', level: 'warning', title: 'No samples for this run yet',
      detail: `No sample of source revision ${run.source.bound_revision} falls inside the run's window.`, to: monitorLink('/thermal', { run: key, basis: i.basis }) });
  }
  if (run?.status === 'running' && run.source.mode === 'SIMULATION' && !run.source.mismatch) {
    if (i.transport === 'disconnected') out.push({ id: 'transport', level: 'error', title: 'Live stream disconnected',
      detail: 'The connection to the application server is down; values shown are the last received ones.', to: whole('/thermal') });
    else if (i.sourceStatus === 'stalled' || i.sourceStatus === 'waiting') out.push({ id: 'stale', level: 'warning', title: 'No new samples',
      detail: 'The stream is connected but no sample arrived in the last few seconds.', to: whole('/thermal') });
  }
  for (const g of detectGaps(i.points)) {
    out.push({ id: `gap-${g.fromX}`, level: 'warning', title: 'Data gap', detail: `No samples for ${g.seconds.toFixed(0)} s (${formatX(g.fromX, i.basis)} → ${formatX(g.toX, i.basis)}).`,
      to: monitorLink('/thermal', { run: key, basis: i.basis, from: g.fromX - g.seconds, to: g.toX + g.seconds }) });
  }
  const p = i.plan;
  if (p && key && p.runId === key && i.nowMs - p.savedMs < 15000) {
    const over = (d: number | null, tol: number) => d !== null && Math.abs(d) > tol;
    if (over(p.dT, p.tolT) || over(p.dP, p.tolP)) {
      const parts = [over(p.dT, p.tolT) ? `rail temperature ${p.dT!.toFixed(2)} K from the plan (±${p.tolT} K)` : '',
        over(p.dP, p.tolP) ? `upstream pressure ${p.dP!.toFixed(2)} bar from the plan (±${p.tolP} bar)` : ''].filter(Boolean).join('; ');
      out.push({ id: 'plan', level: 'warning', title: `Outside plan tolerance — ${p.stepName}`,
        detail: `${parts}. This compares the measurement with the P-T plan; it is not a safety limit.`,
        to: monitorLink('/pt-trajectory', { run: key, basis: i.basis, at: p.atX ?? last }) });
    }
  }
  return out;
}

// P-T publishes its plan comparison so Overview can show tolerance deviations (read-only, per tab).
const PLAN_KEY = 'mh100.planSnapshot';
export function publishPlan(s: PlanSnapshot) { try { sessionStorage.setItem(PLAN_KEY, JSON.stringify(s)); } catch { /* unavailable */ } }
export function readPlan(): PlanSnapshot | null {
  try { const v = sessionStorage.getItem(PLAN_KEY); return v ? (JSON.parse(v) as PlanSnapshot) : null; } catch { return null; }
}
