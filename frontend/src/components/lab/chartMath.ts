export interface LabSeries { label: string; color: string; dashed?: boolean; values: (number | null)[] }

export function bounds(series: LabSeries[]): [number, number] {
  const all = series.flatMap((s) => s.values.filter((v): v is number => v !== null));
  if (!all.length) return [-1, 1];
  const lo = Math.min(...all), hi = Math.max(...all);
  const pad = (hi - lo) * 0.15 || Math.max(Math.abs(hi) * 0.2, 1);
  return [lo - pad, hi + pad];
}

/** Indices where the time since the previous point is far longer than the usual spacing: no samples arrived there. */
export function timeBreaks(times: number[]): Set<number> {
  const dts = times.slice(1).map((t, i) => t - times[i]).filter((d) => d > 0).sort((a, b) => a - b);
  const limit = Math.max(3 * (dts[Math.floor(dts.length / 2)] ?? 1), 3);
  return new Set(times.map((t, i) => (i > 0 && t - times[i - 1] > limit ? i : -1)).filter((i) => i > 0));
}

/** Time spans with no valid reading of a series between two valid ones: missing readings and missing samples alike. */
export function gapSpans(times: number[], values: (number | null)[], breaks = timeBreaks(times)): [number, number][] {
  const spans: [number, number][] = [];
  let last = -1;
  values.forEach((v, i) => {
    if (v === null) return;
    if (last >= 0 && (i - last > 1 || breaks.has(i))) spans.push([times[last], times[i]]);
    last = i;
  });
  return spans;
}

/** SVG path that lifts the pen over every missing reading and every break in time. */
export function linePath(values: (number | null)[], x: (i: number) => number, y: (v: number) => number, breaks: Set<number> = new Set()): string {
  let d = '', down = false;
  values.forEach((v, i) => {
    if (breaks.has(i)) down = false;
    if (v === null) { down = false; return; }
    d += `${down ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`;
    down = true;
  });
  return d;
}

/** What one channel read at a cursor time: the sample at or just before it, or why there is none.
 * reading: a valid value, with the frame time and the time the instrument was read (collected, when known);
 * gap: a sample exists but its reading was not valid; no-sample: no sample arrived near that time; outside: off the data. */
export type CursorRead =
  | { state: 'reading'; value: number; frame: number; collected: number | null }
  | { state: 'gap'; frame: number }
  | { state: 'no-sample'; since: number | null }
  | { state: 'outside' };

export function readAt(times: number[], values: (number | null)[], collected: (number | null)[] | null, t: number, breaks = timeBreaks(times)): CursorRead {
  if (!times.length || t < times[0]) return { state: 'outside' };
  let i = times.length - 1;
  while (i > 0 && times[i] > t) i -= 1;
  // past the last sample by more than the usual spacing, or inside a break in time: nothing was sampled there
  const dts = times.slice(1).map((x, k) => x - times[k]).filter((d) => d > 0).sort((a, b) => a - b);
  const limit = Math.max(3 * (dts[Math.floor(dts.length / 2)] ?? 1), 3);
  if ((i + 1 < times.length && breaks.has(i + 1)) || t - times[i] > limit) return { state: 'no-sample', since: times[i] };
  const v = values[i];
  if (v === null || v === undefined) return { state: 'gap', frame: times[i] };
  return { state: 'reading', value: v, frame: times[i], collected: collected?.[i] ?? null };
}
