/** Small time chart for the Lab Controller pages: the last N minutes, with real gaps where there was no valid reading. */

export interface LabSeries { label: string; color: string; dashed?: boolean; values: (number | null)[] }

const W = 1000, H = 190, LEFT = 56, RIGHT = 16, TOP = 8, BOTTOM = 22;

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

export function LabChart({ times, from, to, series, testId }: { times: number[]; from: number; to: number; series: LabSeries[]; testId: string }) {
  const [lo, hi] = bounds(series);
  const x = (i: number) => LEFT + ((times[i] - from) / Math.max(to - from, 1)) * (W - LEFT - RIGHT);
  const y = (v: number) => TOP + ((hi - v) / (hi - lo)) * (H - TOP - BOTTOM);
  const digits = hi - lo < 1 ? 3 : hi - lo < 10 ? 1 : 0;
  const minutes = (to - from) / 60;
  return (
    <div data-testid={testId}>
      <div style={{ display: 'flex', gap: 16, fontSize: 12, color: '#475569' }}>
        {series.map((s) => (
          <span key={s.label}><span style={{ display: 'inline-block', width: 20, borderTop: `2px ${s.dashed ? 'dashed' : 'solid'} ${s.color}`, verticalAlign: 'middle', marginRight: 6 }} />{s.label}</span>
        ))}
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label={series.map((s) => s.label).join(', ')}>
        {[0, 0.25, 0.5, 0.75, 1].map((f) => {
          const v = hi - f * (hi - lo);
          return (
            <g key={f}>
              <line x1={LEFT} x2={W - RIGHT} y1={y(v)} y2={y(v)} stroke="#e2e8f0" />
              <text x={LEFT - 8} y={y(v) + 4} textAnchor="end" fontSize={11} fill="#64748b">{v.toFixed(digits)}</text>
            </g>
          );
        })}
        {[0, 1 / 3, 2 / 3, 1].map((f) => (
          <text key={f} x={LEFT + f * (W - LEFT - RIGHT)} y={H - 6} textAnchor={f === 0 ? 'start' : f === 1 ? 'end' : 'middle'} fontSize={11} fill="#64748b">
            {f === 1 ? 'Now' : `−${Math.round(minutes * (1 - f))} min`}
          </text>
        ))}
        {series.map((s) => <path key={s.label} d={linePath(s.values, x, y)} fill="none" stroke={s.color} strokeWidth={2} strokeDasharray={s.dashed ? '8 6' : undefined} />)}
      </svg>
    </div>
  );
}
