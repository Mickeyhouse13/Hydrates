/** Physical propagation rate (µm/s) against subcooling (K), one point per saved analysis, with ±1σ bars on both axes.
 *  Only rows the server marked as plotted are drawn, so a px/s rate can never appear here. */
import type { FrontCompareRow } from '../../types/portal';

const W = 640, H = 320, PL = 62, PR = 16, PT = 14, PB = 40;
const COLORS = ['#4dabf7', '#51cf66', '#fcc419', '#ff8787', '#da77f2', '#20c997', '#845ef7'];

export function RateSubcoolingChart({ rows, onSelect, selected }: { rows: FrontCompareRow[]; onSelect?: (id: number) => void; selected?: number | null }) {
  const pts = rows.filter((r) => r.plotted && r.rate_um_s !== null && r.subcooling_k !== null);
  if (pts.length === 0) {
    return (
      <svg viewBox={`0 0 ${W} 80`} width="100%" role="img" aria-label="No analyses to plot" data-testid="rate-chart" data-n="0">
        <text x={W / 2} y={44} fontSize="12" textAnchor="middle" fill="#888">No saved analysis has both a physical rate and an established subcooling yet.</text>
      </svg>
    );
  }
  const xl = pts.map((p) => (p.subcooling_k as number) - (p.subcooling_spread_k ?? 0)), xh = pts.map((p) => (p.subcooling_k as number) + (p.subcooling_spread_k ?? 0));
  const yl = pts.map((p) => (p.rate_um_s as number) - (p.rate_sigma_total_um_s ?? 0)), yh = pts.map((p) => (p.rate_um_s as number) + (p.rate_sigma_total_um_s ?? 0));
  const padX = (Math.max(...xh) - Math.min(...xl)) * 0.08 || 0.5, padY = (Math.max(...yh) - Math.min(...yl)) * 0.12 || 1;
  const x0 = Math.min(...xl) - padX, x1 = Math.max(...xh) + padX, y0 = Math.min(0, Math.min(...yl) - padY), y1 = Math.max(...yh) + padY;
  const sx = (x: number) => PL + ((x - x0) / (x1 - x0 || 1)) * (W - PL - PR);
  const sy = (y: number) => H - PB - ((y - y0) / (y1 - y0 || 1)) * (H - PB - PT);
  const runs = [...new Set(pts.map((p) => p.run_id ?? p.experiment_id))];
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="Propagation rate against subcooling" data-testid="rate-chart" data-n={pts.length}>
      <line x1={PL} y1={H - PB} x2={W - PR} y2={H - PB} stroke="#888" /><line x1={PL} y1={PT} x2={PL} y2={H - PB} stroke="#888" />
      {[0, 1, 2, 3, 4].map((i) => {
        const x = x0 + ((x1 - x0) * i) / 4, y = y0 + ((y1 - y0) * i) / 4;
        return (
          <g key={i}>
            <line x1={PL} x2={W - PR} y1={sy(y)} y2={sy(y)} stroke="#444" strokeWidth={0.4} />
            <text x={PL - 6} y={sy(y) + 3} fontSize="10" textAnchor="end" fill="#888">{y.toFixed(1)}</text>
            <text x={sx(x)} y={H - PB + 14} fontSize="10" textAnchor="middle" fill="#888">{x.toFixed(2)}</text>
          </g>
        );
      })}
      <text x={(PL + W - PR) / 2} y={H - 6} fontSize="11" textAnchor="middle" fill="#aaa">Subcooling (K)</text>
      <text x={14} y={H / 2} fontSize="11" textAnchor="middle" fill="#aaa" transform={`rotate(-90 14 ${H / 2})`}>Rate (µm/s)</text>
      {pts.map((p) => {
        const cx = sx(p.subcooling_k as number), cy = sy(p.rate_um_s as number), ex = p.subcooling_spread_k ?? 0, ey = p.rate_sigma_total_um_s ?? 0;
        const color = COLORS[runs.indexOf(p.run_id ?? p.experiment_id) % COLORS.length];
        return (
          <g key={p.analysis_id} data-testid="rate-point" data-analysis={p.analysis_id} data-rate={p.rate_um_s} data-subcooling={p.subcooling_k} data-source={p.source_mode ?? ''} data-basis={p.subcooling_basis ?? ''}
            style={{ cursor: onSelect ? 'pointer' : undefined }} onClick={() => onSelect?.(p.analysis_id)}>
            <line data-testid="rate-ybar" x1={cx} x2={cx} y1={sy((p.rate_um_s as number) - ey)} y2={sy((p.rate_um_s as number) + ey)} stroke={color} strokeWidth={1.5} />
            <line data-testid="rate-xbar" x1={sx((p.subcooling_k as number) - ex)} x2={sx((p.subcooling_k as number) + ex)} y1={cy} y2={cy} stroke={color} strokeWidth={1.5} />
            <circle cx={cx} cy={cy} r={selected === p.analysis_id ? 6 : 4.5} fill={p.source_mode === 'SIMULATION' ? 'none' : color} stroke={p.source_mode === 'SIMULATION' ? color : '#fff'} strokeWidth={p.source_mode === 'SIMULATION' ? 2 : selected === p.analysis_id ? 1.5 : 0.5} />
            <title>{`Analysis #${p.analysis_id}, run ${p.run_id ?? p.experiment_id} (${p.source_label}): ${p.rate_um_s?.toFixed(2)} ± ${p.rate_sigma_total_um_s?.toFixed(2)} µm/s at ${p.subcooling_k?.toFixed(2)} K`}</title>
          </g>
        );
      })}
    </svg>
  );
}
