import type { GaugeState } from '../../types/gauge';

/** The reminder for the next reading: overdue by at least a second, or how long is left. Null when none is due on this run. */
export function reminder(g: GaugeState | null | undefined, now: number): { due: boolean; text: string } | null {
  if (!g?.due_utc) return null;
  const left = (Date.parse(g.due_utc) - now) / 60_000;
  return left <= 0 ? { due: true, text: `Gauge reading due: ${g.due_because}` } : { due: false, text: `Next gauge reading in ${Math.ceil(left)} min` };
}
