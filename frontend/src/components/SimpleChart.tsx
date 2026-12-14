/** Small dependency-free SVG chart: any number of line and/or scatter series, each with its
 * own x values. Used for model/literature overlays where a shared-x chart would force
 * fabricating alignment. */
import { niceTicks } from '../utils/chartTicks';
import { useMemo } from 'react';

export interface ChartSeries {
  label: string;
  x: number[];
  y: number[];
  color: string;
  /** 'line' (default), 'dashed' or 'points' (hollow markers, e.g. literature data) */
  style?: 'line' | 'dashed' | 'points' | 'area';
  /** 'points' only: a short text beside each point */
  labels?: string[];
}
/** A labelled vertical line at x, e.g. where a protocol stage starts. */
export interface ChartMark { x: number; label: string; color?: string }

interface Props {
  series: ChartSeries[];
  xLabel: string;
  yLabel: string;
  height?: number;
  yMin?: number;
  yMax?: number;
  xMin?: number;
  xMax?: number;
  title?: string;
  /** a vertical time cursor (x in the chart's own x units) with an optional caption */
  cursor?: { x: number; label?: string } | null;
  marks?: ChartMark[];
}

/** The line's runs of finite points: a NaN is a break, so missing data is never bridged. */
function segments(s: ChartSeries): number[][] {
  return s.x.reduce<number[][]>((out, x, i) => {
    if (Number.isFinite(x) && Number.isFinite(s.y[i])) out[out.length - 1].push(i); else if (out[out.length - 1].length) out.push([]);
    return out;
  }, [[]]).filter((g) => g.length > 0);
}

let chartCounter = 0;

export function SimpleChart({ series, xLabel, yLabel, height = 280, yMin, yMax, xMin, xMax, title, cursor, marks }: Props) {
  const clipId = useMemo(() => `sc-clip-${++chartCounter}`, []);
  const perRow = series.some((s) => s.label.length > 28) ? 2 : 3;                 // long names need wider columns
  const legendRows = Math.ceil(series.length / perRow);
  const W = 640, H = height, M = { l: 52, r: 14, t: (title ? 26 : 8) + legendRows * 15, b: 40 };
  const xs = series.flatMap((s) => s.x).filter(Number.isFinite);
  const ys = series.flatMap((s) => s.y).filter(Number.isFinite);
  if (xs.length === 0 || ys.length === 0) return <div role="img" aria-label="empty chart" style={{ height }} />;
  const x0 = xMin ?? Math.min(...xs), x1 = xMax ?? Math.max(...xs);
  const rawLo = yMin ?? Math.min(...ys), rawHi = yMax ?? Math.max(...ys);
  const pad = yMin === undefined && yMax === undefined ? (rawHi - rawLo || 1) * 0.06 : 0;
  const y0 = rawLo - pad, y1 = rawHi + pad;
  const px = (v: number) => M.l + ((v - x0) / (x1 - x0 || 1)) * (W - M.l - M.r);
  const py = (v: number) => H - M.b - ((v - y0) / (y1 - y0 || 1)) * (H - M.t - M.b);
  const xt = niceTicks(x0, x1), yt = niceTicks(y0, y1);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label={title ?? `${yLabel} versus ${xLabel}`}>
      {title && <text x={W / 2} y={16} textAnchor="middle" fontSize={13} fontWeight={600} fill="currentColor">{title}</text>}
      {yt.map((v) => (
        <g key={`y${v}`}>
          <line x1={M.l} x2={W - M.r} y1={py(v)} y2={py(v)} stroke="#8884" />
          <text x={M.l - 6} y={py(v) + 4} textAnchor="end" fontSize={11} fill="currentColor">{+v.toPrecision(4)}</text>
        </g>
      ))}
      {xt.map((v) => (
        <g key={`x${v}`}>
          <line x1={px(v)} x2={px(v)} y1={M.t} y2={H - M.b} stroke="#8883" />
          <text x={px(v)} y={H - M.b + 15} textAnchor="middle" fontSize={11} fill="currentColor">{+v.toPrecision(4)}</text>
        </g>
      ))}
      <rect x={M.l} y={M.t} width={W - M.l - M.r} height={H - M.t - M.b} fill="none" stroke="#8888" />
      <clipPath id={clipId}><rect x={M.l} y={M.t} width={W - M.l - M.r} height={H - M.t - M.b} /></clipPath>
      <text x={(M.l + W - M.r) / 2} y={H - 6} textAnchor="middle" fontSize={12} fill="currentColor">{xLabel}</text>
      <text transform={`translate(14 ${(M.t + H - M.b) / 2}) rotate(-90)`} textAnchor="middle" fontSize={12} fill="currentColor">{yLabel}</text>
      <g clipPath={`url(#${clipId})`}>
      {series.map((s) =>
        s.style === 'area' ? (
          // shaded region between the curve and the top of the plot (e.g. hydrate-stable zone)
          <polygon key={s.label} fill={s.color} fillOpacity={0.12} stroke="none"
            points={[...s.x.map((x, i) => `${px(x).toFixed(1)},${py(s.y[i]).toFixed(1)}`),
              `${px(s.x[s.x.length - 1]).toFixed(1)},${M.t}`, `${px(s.x[0]).toFixed(1)},${M.t}`].join(' ')} />
        ) : s.style === 'points' ? (
          <g key={s.label}>
            {s.x.map((x, i) => (
              <g key={i}><title>{`${s.label}${s.labels ? ` ${s.labels[i]}` : ''}: ${+x.toPrecision(4)}, ${+s.y[i].toPrecision(4)}`}</title>
                <circle cx={px(x)} cy={py(s.y[i])} r={4} fill="none" stroke={s.color} strokeWidth={1.8} />
                {s.labels && <text x={px(x) + 6} y={py(s.y[i]) - 6} fontSize={11} fontWeight={600} fill="currentColor">{s.labels[i]}</text>}</g>))}
          </g>
        ) : (
          <g key={s.label}>{segments(s).map((g) => (
            <polyline key={g[0]} fill="none" stroke={s.color} strokeWidth={2} strokeDasharray={s.style === 'dashed' ? '6 4' : undefined}
              points={g.map((i) => `${px(s.x[i]).toFixed(1)},${py(s.y[i]).toFixed(1)}`).join(' ')} />))}</g>
        ),
      )}
      {marks?.filter((k) => k.x >= x0 && k.x <= x1).map((k) => (
        <g key={k.label} data-testid="chart-mark" data-x={k.x}>
          <line x1={px(k.x)} x2={px(k.x)} y1={M.t} y2={H - M.b} stroke={k.color ?? '#868e96'} strokeWidth={1} strokeDasharray="2 3" />
          <text x={px(k.x) + 3} y={k.color ? M.t + 24 : M.t + 11} fontSize={11} fontWeight={600} fill="currentColor">{k.label}</text>
        </g>))}
      {cursor && cursor.x >= x0 && cursor.x <= x1 && (
        <g data-testid="chart-cursor" data-x={cursor.x}>
          <line x1={px(cursor.x)} x2={px(cursor.x)} y1={M.t} y2={H - M.b} stroke="#212529" strokeWidth={1.5} strokeDasharray="3 3" />
          {cursor.label && <text x={Math.min(px(cursor.x) + 4, W - 80)} y={M.t + 11} fontSize={10} fill="currentColor">{cursor.label}</text>}
        </g>
      )}
      </g>
      {series.map((s, i) => (
        <g key={`lg${s.label}`} transform={`translate(${M.l + 8 + (i % perRow) * (570 / perRow)} ${(title ? 26 : 8) + 6 + Math.floor(i / perRow) * 15})`}>
          {s.style === 'area'
            ? <rect x={0} y={-5} width={16} height={10} fill={s.color} fillOpacity={0.25} />
            : s.style === 'points'
            ? <circle cx={8} cy={0} r={4} fill="none" stroke={s.color} strokeWidth={1.8} />
            : <line x1={0} x2={16} y1={0} y2={0} stroke={s.color} strokeWidth={2} strokeDasharray={s.style === 'dashed' ? '5 3' : undefined} />}
          <text x={22} y={4} fontSize={11} fill="currentColor">{s.label}</text>
        </g>
      ))}
    </svg>
  );
}
