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
