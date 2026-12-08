import { Text } from '@mantine/core';
import type { FigureData } from '../utils/api';

const COLORS = ['#4dabf7', '#51cf66', '#fcc419', '#ff8787', '#da77f2', '#20c997', '#845ef7'];

/** A dependency-free multi-series line/scatter chart. Each series may have its own x values
 * and length (needed for Fig 3a's model curve + sparse table points + single operating marker) --
 * a shared-x charting library would force fabricating alignment that was never measured. */
export function MultiSeriesChart({ data, height = 320 }: { data: FigureData; height?: number }) {
  const series = data.series ?? [];
  const W = 640, H = height, M = { l: 56, r: 12, t: 12, b: 36 };
  const allX = series.flatMap((s) => s.x);
  const allY = series.flatMap((s) => s.y);
  if (allX.length === 0) {
    return <Text size="sm" c="dimmed" ta="center" py="xl">No plottable data for this figure yet.</Text>;
  }
  const [xMin, xMax] = [Math.min(...allX), Math.max(...allX)];
  const [yMin, yMax] = [Math.min(0, Math.min(...allY)), Math.max(...allY)];
  const sx = (x: number) => M.l + ((x - xMin) / (xMax - xMin || 1)) * (W - M.l - M.r);
  const sy = (y: number) => H - M.b - ((y - yMin) / (yMax - yMin || 1)) * (H - M.t - M.b);
  const nGrid = 5;

  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height }}>
      {Array.from({ length: nGrid + 1 }, (_, i) => {
        const y = yMin + (i / nGrid) * (yMax - yMin);
        return (
          <g key={i}>
            <line x1={M.l} x2={W - M.r} y1={sy(y)} y2={sy(y)} stroke="#333" strokeWidth={0.5} />
            <text x={M.l - 6} y={sy(y) + 3} fontSize={9} fill="#888" textAnchor="end">{y.toFixed(1)}</text>
          </g>
        );
      })}
      {Array.from({ length: nGrid + 1 }, (_, i) => {
        const x = xMin + (i / nGrid) * (xMax - xMin);
        return (
          <text key={i} x={sx(x)} y={H - M.b + 14} fontSize={9} fill="#888" textAnchor="middle">
            {Math.abs(x) >= 100 ? x.toFixed(0) : x.toFixed(2)}
          </text>
        );
      })}
      <text x={10} y={H / 2} fontSize={10} fill="#aaa" transform={`rotate(-90 10 ${H / 2})`}>{data.y_label}</text>
      <text x={W / 2} y={H - 4} fontSize={10} fill="#aaa" textAnchor="middle">{data.x_label}</text>
      {series.map((s, i) => {
        const color = COLORS[i % COLORS.length];
        const pts = s.x.map((x, j) => [sx(x), sy(s.y[j])] as const);
        if (s.style === 'marker') {
          return pts.map(([px, py], j) => (
            <path key={`${i}-${j}`} d={`M${px - 6},${py} L${px},${py - 6} L${px + 6},${py} L${px},${py + 6} Z`} fill={color} stroke="#fff" strokeWidth={0.5} />
          ));
        }
        if (s.style === 'points') {
          return pts.map(([px, py], j) => <circle key={`${i}-${j}`} cx={px} cy={py} r={3} fill={color} />);
        }
        return <polyline key={i} points={pts.map(([px, py]) => `${px},${py}`).join(' ')} fill="none" stroke={color} strokeWidth={1.6} />;
      })}
      <g>
        {series.map((s, i) => (
          <g key={i} transform={`translate(${M.l + (i % 3) * 190}, ${12 + Math.floor(i / 3) * 14})`}>
            <rect width={10} height={3} y={4} fill={COLORS[i % COLORS.length]} />
            <text x={14} y={9} fontSize={9} fill="#ccc">{s.name}</text>
          </g>
        ))}
      </g>
    </svg>
  );
}

