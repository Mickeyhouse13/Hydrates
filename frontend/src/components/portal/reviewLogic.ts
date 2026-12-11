/** Time-axis helpers for Run Review. Every time is unix seconds (UTC), the one clock the review bundle uses. */
import type { ReviewBundle } from '../../types/runReview';

/** The item nearest to t, with its signed offset (item time minus t). Items without a time are ignored. */
export function nearest<T extends { t: number | null }>(items: T[], t: number): { item: T; dt: number } | null {
  let best: { item: T; dt: number } | null = null;
  for (const item of items) {
    if (item.t === null) continue;
    const dt = item.t - t;
    if (!best || Math.abs(dt) < Math.abs(best.dt)) best = { item, dt };
  }
  return best;
}

/** The reading of a series at t: the nearest point, if it is within maxGap seconds (otherwise there is no reading there). */
export function valueAt(points: [number, number][], t: number, maxGap: number): { value: number; dt: number } | null {
  const n = nearest(points.map(([pt, value]) => ({ t: pt, value })), t);
  return n && Math.abs(n.dt) <= maxGap ? { value: n.item.value, dt: n.dt } : null;
}

/** Every moment the cursor can step to: spectra, frames and events, sorted and without repeats. */
export function moments(b: ReviewBundle): number[] {
  const ts = [...b.spectra, ...b.frames].map((x) => x.t).filter((t): t is number => t !== null).concat(b.events.map((e) => e.t));
  return [...new Set(ts)].sort((a, c) => a - c);
}

/** The next (dir 1) or previous (dir -1) moment after t, or t itself at either end. */
export function step(ms: number[], t: number, dir: 1 | -1): number {
  if (dir === 1) return ms.find((m) => m > t + 1e-6) ?? t;
  for (let i = ms.length - 1; i >= 0; i--) if (ms[i] < t - 1e-6) return ms[i];
  return t;
}

/** Signed seconds as a short duration: "+2 min 05 s", "−12 s". */
export function fmtOffset(dt: number): string {
  const s = Math.round(Math.abs(dt));
  const sign = dt < 0 ? '−' : '+';
  if (s < 60) return `${sign}${s} s`;
  const m = Math.floor(s / 60);
  return m < 60 ? `${sign}${m} min ${String(s % 60).padStart(2, '0')} s` : `${sign}${Math.floor(m / 60)} h ${String(m % 60).padStart(2, '0')} min`;
}

/** Clock time in UTC, HH:MM:SS. */
export function fmtClock(t: number): string {
  return new Date(t * 1000).toISOString().slice(11, 19);
}

/** A typical spacing of a series, for deciding how far from a point a reading still counts. */
export function typicalGap(points: [number, number][]): number {
  if (points.length < 2) return 60;
  const d = points.slice(1).map(([t], i) => t - points[i][0]).filter((x) => x > 0).sort((a, c) => a - c);
  return d.length ? Math.max(3 * d[Math.floor(d.length / 2)], 5) : 60;
}
