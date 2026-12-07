/** A saved frame with its operator marks. Positions are image pixels; a scale bar and physical lengths appear only for a
 *  frame whose pixel scale is verified. Placing a mark is a local, pending action until the operator saves it. */
import { useRef, useState } from 'react';
import { Text } from '@mantine/core';
import type { EvidenceCalibration, EvidenceObservation } from '../../types/portal';
import { pointerToPixel, scaleBar, verifiedScale } from '../../utils/evidenceMarks';

export interface PendingMark { x: number; y: number }

interface Props {
  src: string;
  alt: string;
  width: number;
  height: number;
  calibration: EvidenceCalibration | null;
  observations: EvidenceObservation[];
  /** set to let the operator place a mark by clicking; omit for read-only review */
  onPlace?: (p: PendingMark) => void;
  pending?: PendingMark | null;
  highlightId?: number | null;
}

const COLOR = { candidate_onset: '#fab005', front_position: '#22b8cf' } as const;

export function FrameViewer({ src, alt, width, height, calibration, observations, onPlace, pending, highlightId }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const [hover, setHover] = useState<PendingMark | null>(null);
  const cal = verifiedScale(calibration);
  const bar = cal ? scaleBar(cal, width * 0.2) : null;
  const r = Math.max(width, height) / 90;
  const locate = (e: React.MouseEvent) => {
    const b = ref.current?.getBoundingClientRect();
    return b ? pointerToPixel(e.clientX, e.clientY, b, { width, height }) : null;
  };
  return (
    <div ref={ref} data-testid="frame-viewer" style={{ position: 'relative', lineHeight: 0, cursor: onPlace ? 'crosshair' : 'default', background: '#111', borderRadius: 4 }}
      onClick={(e) => { const p = locate(e); if (p && onPlace) onPlace(p); }}
      onMouseMove={(e) => setHover(locate(e))} onMouseLeave={() => setHover(null)}>
      <img src={src} alt={alt} style={{ width: '100%', display: 'block', borderRadius: 4 }} draggable={false} data-testid="frame-image" />
      <svg viewBox={`0 0 ${width} ${height}`} style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', pointerEvents: 'none' }} aria-label="Marks on this frame">
        {observations.filter((o) => o.data.x_px !== undefined).map((o) => (
          <g key={o.id} data-testid={`mark-${o.kind}`} data-x={o.data.x_px} data-y={o.data.y_px}>
            <circle cx={o.data.x_px} cy={o.data.y_px} r={o.id === highlightId ? r * 1.6 : r} fill="none" stroke={COLOR[o.kind as keyof typeof COLOR] ?? '#fff'} strokeWidth={r / 3} />
            <line x1={(o.data.x_px as number) - r * 1.6} y1={o.data.y_px} x2={(o.data.x_px as number) + r * 1.6} y2={o.data.y_px} stroke={COLOR[o.kind as keyof typeof COLOR] ?? '#fff'} strokeWidth={r / 5} />
            <line x1={o.data.x_px} y1={(o.data.y_px as number) - r * 1.6} x2={o.data.x_px} y2={(o.data.y_px as number) + r * 1.6} stroke={COLOR[o.kind as keyof typeof COLOR] ?? '#fff'} strokeWidth={r / 5} />
          </g>
        ))}
        {pending && <circle cx={pending.x} cy={pending.y} r={r} fill="rgba(255,255,255,0.25)" stroke="#fff" strokeDasharray={`${r / 2} ${r / 2}`} strokeWidth={r / 4} data-testid="mark-pending" />}
        {bar && (
          <g data-testid="scale-bar">
            <rect x={width * 0.04} y={height * 0.93} width={bar.px} height={height * 0.012} fill="#fff" stroke="#000" strokeWidth={0.5} />
            <text x={width * 0.04} y={height * 0.915} fill="#fff" stroke="#000" strokeWidth={0.4} fontSize={height * 0.035}>{bar.label}</text>
          </g>
        )}
      </svg>
      {hover && (
        <Text size="xs" c="white" style={{ position: 'absolute', right: 6, bottom: 4, background: 'rgba(0,0,0,.6)', padding: '0 4px', borderRadius: 3, lineHeight: 1.4 }} data-testid="frame-cursor">
          x {hover.x.toFixed(1)} px, y {hover.y.toFixed(1)} px
        </Text>
      )}
    </div>
  );
}
