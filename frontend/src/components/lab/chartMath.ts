export interface LabSeries { label: string; color: string; dashed?: boolean; values: (number | null)[] }

export function bounds(series: LabSeries[]): [number, number] {
  const all = series.flatMap((s) => s.values.filter((v): v is number => v !== null));
  if (!all.length) return [-1, 1];
  const lo = Math.min(...all), hi = Math.max(...all);
  const pad = (hi - lo) * 0.15 || Math.max(Math.abs(hi) * 0.2, 1);
  return [lo - pad, hi + pad];
}

/** SVG path that lifts the pen over every missing reading. */
export function linePath(values: (number | null)[], x: (i: number) => number, y: (v: number) => number): string {
  let d = '', down = false;
  values.forEach((v, i) => {
    if (v === null) { down = false; return; }
    d += `${down ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`;
    down = true;
  });
  return d;
}
