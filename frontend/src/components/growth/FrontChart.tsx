/** Front position along the capillary axis against elapsed time, with the fitted line over the chosen interval and a residual panel.
 *  Physical units (µm) only when every plotted point has them; otherwise pixels. */
import type { FrontPoint } from '../../types/portal';

interface Props { points: FrontPoint[]; physical: boolean; slopePxS: number | null; interceptPx: number | null; scaleUm: number | null; interval: { from: number | null; to: number | null };
  /** the frame shown beside the chart, and what a click on a point selects */
  picked?: string | null; onPick?: (evidenceId: string) => void }

const W = 620, H1 = 240, H2 = 90, PL = 60, PR = 14, PT = 12, PB = 30;

export function FrontChart({ points, physical, slopePxS, interceptPx, scaleUm, interval, picked = null, onPick }: Props) {
  const timed = points.filter((p) => p.t_s !== null);
  const unit = physical ? 'µm' : 'px';
  const pos = (p: FrontPoint) => (physical ? (p.position_um ?? p.position_px) : p.position_px);
  const scale = physical && scaleUm ? scaleUm : 1;
  if (timed.length === 0) {
    return (
      <div data-testid="front-untimed" style={{ padding: 8 }}>
        <svg viewBox={`0 0 ${W} ${H1}`} width="100%" role="img" aria-label="Front position by frame order (no acquisition times)" data-testid="front-chart" data-mode="order">
          {points.map((p, i) => <circle key={p.observation_id} cx={PL + (i / Math.max(points.length - 1, 1)) * (W - PL - PR)} cy={H1 - PB - (p.position_px - Math.min(...points.map((q) => q.position_px))) / (Math.max(...points.map((q) => q.position_px)) - Math.min(...points.map((q) => q.position_px)) || 1) * (H1 - PB - PT)} r={4} fill="#868e96" data-testid="front-point" />)}
          <text x={W / 2} y={H1 - 6} fontSize="11" textAnchor="middle" fill="#666">Frame order (no acquisition timestamps — elapsed time unavailable)</text>
          <text x={12} y={H1 / 2} fontSize="11" textAnchor="middle" fill="#666" transform={`rotate(-90 12 ${H1 / 2})`}>Position along axis (px)</text>
        </svg>
      </div>
    );
  }
  const ts = timed.map((p) => p.t_s as number), ys = timed.map(pos);
  const x0 = Math.min(...ts), x1 = Math.max(...ts), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const sx = (t: number) => PL + ((t - x0) / (x1 - x0 || 1)) * (W - PL - PR);
  const sy = (y: number) => H1 - PB - ((y - y0) / (y1 - y0 || 1)) * (H1 - PB - PT);
  const fitPts = timed.filter((p) => p.in_fit);
  const line = slopePxS !== null && interceptPx !== null && fitPts.length >= 2
    ? [Math.min(...fitPts.map((p) => p.t_s as number)), Math.max(...fitPts.map((p) => p.t_s as number))].map((t) => ({ t, y: (interceptPx + slopePxS * t) * scale })) : null;
  const res = fitPts.map((p) => ({ t: p.t_s as number, r: physical ? (p.residual_um ?? 0) : (p.residual_px ?? 0) }));
  const rmax = Math.max(...res.map((r) => Math.abs(r.r)), 1e-9);
  const sr = (r: number) => H2 / 2 + (-r / rmax) * (H2 / 2 - 8);
  return (
    <div data-testid="front-chart-wrap">
      <svg viewBox={`0 0 ${W} ${H1}`} width="100%" role="img" aria-label={`Front position (${unit}) against elapsed time`} data-testid="front-chart" data-mode="time" data-unit={unit}>
        {interval.from !== null && interval.to !== null && <rect x={sx(Math.max(interval.from, x0))} y={PT} width={Math.max(sx(Math.min(interval.to, x1)) - sx(Math.max(interval.from, x0)), 0)} height={H1 - PB - PT} fill="rgba(34,139,230,.08)" />}
        <line x1={PL} y1={H1 - PB} x2={W - PR} y2={H1 - PB} stroke="#888" /><line x1={PL} y1={PT} x2={PL} y2={H1 - PB} stroke="#888" />
        {[0, 1, 2, 3, 4].map((i) => { const t = x0 + ((x1 - x0) * i) / 4, y = y0 + ((y1 - y0) * i) / 4; return (
          <g key={i}><text x={sx(t)} y={H1 - PB + 14} fontSize="10" textAnchor="middle" fill="#666">{t.toFixed(1)}</text><text x={PL - 6} y={sy(y) + 3} fontSize="10" textAnchor="end" fill="#666">{y.toFixed(physical ? 0 : 1)}</text></g>); })}
        {line && <line data-testid="front-fit-line" x1={sx(line[0].t)} y1={sy(line[0].y)} x2={sx(line[1].t)} y2={sy(line[1].y)} stroke="#e8590c" strokeWidth="1.6" />}
        {timed.map((p) => (
          <circle key={p.observation_id} data-testid="front-point" data-in-fit={p.in_fit ? 'yes' : 'no'} data-t={p.t_s} data-pos={pos(p)} cx={sx(p.t_s as number)} cy={sy(pos(p))} r={p.evidence_id === picked ? 7 : 4}
            onClick={onPick ? () => onPick(p.evidence_id) : undefined} style={onPick ? { cursor: 'pointer' } : undefined}
            fill={p.in_fit ? '#228be6' : 'white'} stroke={p.in_fit ? '#1864ab' : '#868e96'} strokeWidth="1.5"><title>{p.frame_file}{p.exclusion_reason ? ` — ${p.exclusion_reason}` : ''}</title></circle>
        ))}
        <text x={(PL + W) / 2} y={H1 - 4} fontSize="11" textAnchor="middle" fill="#666">Elapsed time (s)</text>
        <text x={12} y={H1 / 2} fontSize="11" textAnchor="middle" fill="#666" transform={`rotate(-90 12 ${H1 / 2})`}>Position along axis ({unit})</text>
      </svg>
      {res.length > 0 && (
        <svg viewBox={`0 0 ${W} ${H2}`} width="100%" role="img" aria-label={`Fit residuals (${unit})`} data-testid="front-residuals">
          <line x1={PL} y1={H2 / 2} x2={W - PR} y2={H2 / 2} stroke="#adb5bd" strokeDasharray="3 3" />
          {res.map((r, i) => <circle key={i} data-testid="residual-point" data-residual={r.r} cx={sx(r.t)} cy={sr(r.r)} r={3} fill="#e8590c" />)}
          <text x={PL - 6} y={14} fontSize="10" textAnchor="end" fill="#666">+{rmax.toPrecision(2)}</text><text x={PL - 6} y={H2 - 4} fontSize="10" textAnchor="end" fill="#666">−{rmax.toPrecision(2)}</text>
          <text x={W - PR} y={H2 - 2} fontSize="10" textAnchor="end" fill="#666">Residuals ({unit})</text>
        </svg>
      )}
    </div>
  );
}
