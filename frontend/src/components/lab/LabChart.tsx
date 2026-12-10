/** Small time chart for the Lab Controller pages: the last N minutes, with real gaps where there was no valid reading. */

import type { PointerEvent } from 'react';
import { bounds, gapSpans, linePath, timeBreaks, type LabSeries } from './chartMath';

const W = 1000, H = 190, LEFT = 56, RIGHT = 16, TOP = 8, BOTTOM = 22;

/** axis "ago": ticks count back from now (live); "elapsed": ticks count up from the start of a saved run.
 * marker (unix s): one moment a link pointed at, drawn as a vertical line when it falls inside the chart.
 * cursor (unix s): a time shared with other charts on the page; onCursor reports hover (null on leave) and click (pin). */
export function LabChart({ times, from, to, series, testId, axis = 'ago', marker = null, cursor = null, onCursor }: {
  times: number[]; from: number; to: number; series: LabSeries[]; testId: string; axis?: 'ago' | 'elapsed'; marker?: number | null;
  cursor?: number | null; onCursor?: (t: number | null, pin: boolean) => void;
}) {
  const timeAt = (e: PointerEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const vx = r.width ? ((e.clientX - r.left) / r.width) * W : LEFT;
    const f = Math.min(Math.max((vx - LEFT) / (W - LEFT - RIGHT), 0), 1);
    return from + f * Math.max(to - from, 0);
  };
  const [lo, hi] = bounds(series);
  const x = (i: number) => LEFT + ((times[i] - from) / Math.max(to - from, 1)) * (W - LEFT - RIGHT);
  const y = (v: number) => TOP + ((hi - v) / (hi - lo)) * (H - TOP - BOTTOM);
  const digits = hi - lo < 1 ? 3 : hi - lo < 10 ? 1 : 0;
  const span = Math.max(to - from, 0);
  const tick = (f: number) => {
    const s = axis === 'elapsed' ? f * span : (1 - f) * span;
    if (axis === 'ago' && f === 1) return 'Now';
    const text = span < 120 ? `${Math.round(s)} s` : `${Math.round(s / 60)} min`;
    return axis === 'elapsed' ? `+${text}` : `−${text}`;
  };
  const breaks = timeBreaks(times);
  const gaps = series.length ? gapSpans(times, series[0].values, breaks) : [];
  return (
    <div data-testid={testId}>
      <div style={{ display: 'flex', gap: 16, fontSize: 12, color: '#475569' }}>
        {series.map((s) => (
          <span key={s.label}><span style={{ display: 'inline-block', width: 20, borderTop: `2px ${s.dashed ? 'dashed' : 'solid'} ${s.color}`, verticalAlign: 'middle', marginRight: 6 }} />{s.label}</span>
        ))}
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label={series.map((s) => s.label).join(', ')} data-testid={`${testId}-svg`}
        style={onCursor ? { cursor: 'crosshair', touchAction: 'none' } : undefined}
        onPointerMove={onCursor && ((e) => onCursor(timeAt(e), false))} onPointerLeave={onCursor && (() => onCursor(null, false))}
        onClick={onCursor && ((e) => onCursor(timeAt(e as unknown as PointerEvent<SVGSVGElement>), true))}>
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
            {tick(f)}
          </text>
        ))}
        {gaps.map(([a, b]) => {
          const xa = LEFT + ((a - from) / Math.max(to - from, 1)) * (W - LEFT - RIGHT), xb = LEFT + ((b - from) / Math.max(to - from, 1)) * (W - LEFT - RIGHT);
          return <rect key={a} data-testid={`${testId}-gap`} x={xa} y={TOP} width={Math.max(xb - xa, 2)} height={H - TOP - BOTTOM} fill="#94a3b8" opacity={0.18}><title>No valid sample</title></rect>;
        })}
        {marker !== null && marker >= from && marker <= to && (() => {
          const xm = LEFT + ((marker - from) / Math.max(to - from, 1)) * (W - LEFT - RIGHT);
          return <line data-testid={`${testId}-marker`} x1={xm} x2={xm} y1={TOP} y2={H - BOTTOM} stroke="#334155" strokeWidth={1.5} strokeDasharray="3 3"><title>Linked moment</title></line>;
        })()}
        {cursor !== null && cursor >= from && cursor <= to && (() => {
          const xc = LEFT + ((cursor - from) / Math.max(to - from, 1)) * (W - LEFT - RIGHT);
          return <line data-testid={`${testId}-cursor`} x1={xc} x2={xc} y1={TOP} y2={H - BOTTOM} stroke="#0f172a" strokeWidth={1} pointerEvents="none" />;
        })()}
        {series.map((s) => <path key={s.label} d={linePath(s.values, x, y, breaks)} fill="none" stroke={s.color} strokeWidth={2} strokeDasharray={s.dashed ? '8 6' : undefined} />)}
      </svg>
    </div>
  );
}
