/** Raman spectrum plot: Raman shift (cm⁻¹) against intensity. Raw and processed views; optional reference bands; operator
 *  peak markers drawn by review state so a manual marker, an algorithm suggestion and a confirmed identification differ. */
import { useRef } from 'react';
import type { EvidenceObservation } from '../../types/portal';
import { REFERENCE_BANDS } from '../../utils/evidenceMarks';

export interface Series { x: number[]; y: number[] }

interface Props {
  raw: Series;
  processed?: Series | null;
  view: 'raw' | 'processed';
  markers: EvidenceObservation[];
  showReference: boolean;
  onPick?: (cm1: number, intensity: number) => void;
  /** pending (not yet saved) suggestion positions to preview */
  suggestions?: { position_cm1: number; intensity: number }[];
}

const STATE_COLOR: Record<string, string> = { manual: '#7048e8', suggested: '#868e96', confirmed: '#2f9e44', rejected: '#fa5252' };
const W = 640, H = 260, PAD_L = 56, PAD_B = 34, PAD_T = 12, PAD_R = 12;

export function SpectrumView({ raw, processed, view, markers, showReference, onPick, suggestions }: Props) {
  const ref = useRef<SVGSVGElement>(null);
  const s = view === 'processed' && processed ? processed : raw;
  if (s.x.length < 2) return <div data-testid="spectrum-empty">The spectrum has too few points to plot.</div>;
  const x0 = Math.min(...s.x), x1 = Math.max(...s.x), y0 = Math.min(...s.y), y1 = Math.max(...s.y);
  const sx = (x: number) => PAD_L + ((x - x0) / (x1 - x0 || 1)) * (W - PAD_L - PAD_R);
  const sy = (y: number) => H - PAD_B - ((y - y0) / (y1 - y0 || 1)) * (H - PAD_B - PAD_T);
  const yAt = (cm1: number) => { let best = 0; for (let i = 1; i < s.x.length; i++) if (Math.abs(s.x[i] - cm1) < Math.abs(s.x[best] - cm1)) best = i; return s.y[best]; };
  const click = (e: React.MouseEvent) => {
    if (!onPick || !ref.current) return;
    const b = ref.current.getBoundingClientRect();
    const fx = ((e.clientX - b.left) / b.width) * W;
    const cm1 = x0 + ((fx - PAD_L) / (W - PAD_L - PAD_R)) * (x1 - x0);
    if (cm1 < x0 || cm1 > x1) return;
    let best = 0;
    for (let i = 1; i < s.x.length; i++) if (Math.abs(s.x[i] - cm1) < Math.abs(s.x[best] - cm1)) best = i;
    onPick(s.x[best], s.y[best]);
  };
  const ticks = Array.from({ length: 5 }, (_, i) => x0 + ((x1 - x0) * i) / 4);
  return (
    <svg ref={ref} viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label={`Raman spectrum, ${view} view`} data-testid="raman-plot" data-view={view} data-points={s.x.length}
      onClick={click} style={{ cursor: onPick ? 'crosshair' : 'default', background: 'var(--mantine-color-body)' }}>
      {showReference && REFERENCE_BANDS.map((b) => b.cm1 >= x0 && b.cm1 <= x1 && (
        <g key={b.cm1} data-testid="reference-band">
          <line x1={sx(b.cm1)} x2={sx(b.cm1)} y1={PAD_T} y2={H - PAD_B} stroke="#adb5bd" strokeDasharray="3 3" />
          <text x={sx(b.cm1)} y={PAD_T + 9} fontSize="9" fill="#868e96" textAnchor={b.cm1 === 2916 ? 'start' : 'end'}>{b.label}</text>
        </g>
      ))}
      <polyline fill="none" stroke={view === 'processed' ? '#2f9e44' : '#228be6'} strokeWidth="1.4" points={s.x.map((x, i) => `${sx(x)},${sy(s.y[i])}`).join(' ')} />
      <line x1={PAD_L} y1={H - PAD_B} x2={W - PAD_R} y2={H - PAD_B} stroke="#888" /><line x1={PAD_L} y1={PAD_T} x2={PAD_L} y2={H - PAD_B} stroke="#888" />
      {ticks.map((t) => (<g key={t}><line x1={sx(t)} x2={sx(t)} y1={H - PAD_B} y2={H - PAD_B + 4} stroke="#888" /><text x={sx(t)} y={H - PAD_B + 15} fontSize="10" textAnchor="middle" fill="#666">{t.toFixed(0)}</text></g>))}
      <text x={(PAD_L + W) / 2} y={H - 4} fontSize="11" textAnchor="middle" fill="#666">Raman shift (cm⁻¹)</text>
      <text x={12} y={H / 2} fontSize="11" textAnchor="middle" fill="#666" transform={`rotate(-90 12 ${H / 2})`}>Intensity ({view === 'processed' ? 'baseline-subtracted' : 'raw'})</text>
      {(suggestions ?? []).map((p, i) => (
        <g key={`s${i}`} data-testid="suggestion-preview"><circle cx={sx(p.position_cm1)} cy={sy(p.intensity)} r={4} fill="none" stroke="#868e96" strokeDasharray="2 2" /></g>
      ))}
      {markers.filter((m) => m.data.position_cm1 !== undefined).map((m) => {
        const cm1 = m.data.position_cm1 as number, c = STATE_COLOR[m.status] ?? '#7048e8';
        const sameView = (m.data.view ?? 'raw') === view;
        const y = sameView && m.data.intensity != null ? m.data.intensity : yAt(cm1);
        return (
          <g key={m.id} data-testid={`peak-${m.status}`} data-cm1={cm1}>
            <line x1={sx(cm1)} x2={sx(cm1)} y1={sy(y) - 6} y2={PAD_T + 14} stroke={c} strokeDasharray={m.status === 'confirmed' ? undefined : '3 2'} />
            <polygon points={`${sx(cm1)},${sy(y) - 2} ${sx(cm1) - 4},${sy(y) - 9} ${sx(cm1) + 4},${sy(y) - 9}`} fill={c} />
            <text x={sx(cm1)} y={PAD_T + 10} fontSize="9" textAnchor="middle" fill={c}>{cm1.toFixed(1)}{m.status === 'confirmed' && m.assignment ? ` ${m.assignment}` : ''}</text>
          </g>
        );
      })}
    </svg>
  );
}
