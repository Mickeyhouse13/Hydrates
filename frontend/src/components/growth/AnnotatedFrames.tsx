/** The run's frames with what was measured on them: the front mark, the candidate onset and the capillary axis the positions are
 *  measured along. Axis ticks are in µm only when the frame's own pixel scale is verified; otherwise they are in pixels. Read-only. */
import { useState } from 'react';
import { Anchor, Badge, Button, Card, Group, Text, Title } from '@mantine/core';
import { Link } from 'react-router-dom';
import type { FrontPoint, FrontResult, PortalEvidence } from '../../types/portal';
import { portalApi } from '../../utils/portalApi';
import { axisTicks } from '../../utils/frontAnalysis';
import { verifiedScale } from '../../utils/evidenceMarks';
import { fmtTs } from '../portal/format';
import { FrameViewer } from '../evidence/FrameViewer';

interface Props { runKey: string; frames: PortalEvidence[]; result: FrontResult | null; picked: string | null; onPick: (evidenceId: string) => void }

export function AnnotatedFrames({ runKey, frames, result, picked, onPick }: Props) {
  const [broken, setBroken] = useState<string | null>(null);
  if (frames.length === 0) return null;
  const at = Math.max(0, frames.findIndex((f) => f.id === picked));
  const f = frames[at];
  const dim = f.dimensions!;
  const cal = verifiedScale(f.calibration);
  const axis = result?.axis ?? null;
  const ticks = axis ? axisTicks(axis, dim.width_px, dim.height_px, cal?.um_per_px ?? null) : null;
  const pt: FrontPoint | undefined = result?.points.find((p) => p.evidence_id === f.id);
  const marks = f.observations.filter((o) => o.kind === 'front_position' || o.kind === 'candidate_onset');
  const size = Math.max(dim.width_px, dim.height_px);
  return (
    <Card withBorder p="sm" mt="sm" data-testid="ra-frames">
      <Group justify="space-between" mb={6}>
        <Title order={6}>Annotated frames</Title>
        <Group gap={6}>
          <Button size="compact-xs" variant="default" disabled={at === 0} onClick={() => onPick(frames[at - 1].id)} data-testid="ra-frame-prev">Previous</Button>
          <Text size="xs" data-testid="ra-frame-count">{at + 1} of {frames.length}</Text>
          <Button size="compact-xs" variant="default" disabled={at === frames.length - 1} onClick={() => onPick(frames[at + 1].id)} data-testid="ra-frame-next">Next</Button>
        </Group>
      </Group>
      {broken === f.id ? <Text size="xs" c="red">This frame's image file could not be loaded.</Text> : (
        <div style={{ position: 'relative' }} onErrorCapture={() => setBroken(f.id)}>
          <FrameViewer src={portalApi.evidenceUrl(runKey, f.file)} alt={`Frame ${f.original_filename ?? f.file} with its marks`} width={dim.width_px} height={dim.height_px}
            calibration={f.calibration} observations={marks} highlightId={pt?.observation_id ?? null} />
          {ticks && (
            <svg viewBox={`0 0 ${dim.width_px} ${dim.height_px}`} style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', pointerEvents: 'none' }}
              role="img" aria-label={`Capillary axis in ${ticks.unit}`} data-testid="ra-frame-axis" data-unit={ticks.unit}>
              <line x1={ticks.from.x} y1={ticks.from.y} x2={ticks.to.x} y2={ticks.to.y} stroke="#ff922b" strokeWidth={size / 400} />
              {ticks.ticks.map((t) => (
                <g key={t.label}>
                  <line x1={t.x - ticks.normal.x * size / 90} y1={t.y - ticks.normal.y * size / 90} x2={t.x + ticks.normal.x * size / 90} y2={t.y + ticks.normal.y * size / 90} stroke="#ff922b" strokeWidth={size / 400} />
                  <text x={t.x + ticks.normal.x * size / 32} y={t.y + ticks.normal.y * size / 32} fill="#ffd8a8" stroke="#000" strokeWidth={size / 2500} fontSize={size / 45} textAnchor="middle" dominantBaseline="middle">{t.label}</text>
                </g>
              ))}
            </svg>
          )}
        </div>
      )}
      <Group gap={6} mt={6}>
        {pt && <Badge size="xs" variant="light" color={pt.in_fit ? 'blue' : 'gray'} data-testid="ra-frame-in-fit">{pt.in_fit ? 'in the fit' : pt.exclusion_reason ?? 'not in the fit'}</Badge>}
        <Text size="xs" data-testid="ra-frame-position">
          {f.acquired_utc ? fmtTs(f.acquired_utc) : 'no acquisition time'}
          {pt ? ` · ${pt.t_s !== null ? `t = ${pt.t_s.toFixed(1)} s · ` : ''}front at ${pt.position_um !== null ? `${pt.position_um.toFixed(1)} µm` : `${pt.position_px.toFixed(1)} px`} along the axis` : ' · this frame’s mark is not included'}
        </Text>
        <Anchor component={Link} size="xs" to={`/raman-microscope?section=microscope&run=${encodeURIComponent(runKey)}&item=${encodeURIComponent(f.id)}`}>open frame</Anchor>
      </Group>
      <Text size="xs" c="dimmed" data-testid="ra-frame-scale">
        {cal ? `Axis in µm: ${cal.um_per_px} ± ${cal.um_per_px_sigma} µm/px, ${cal.reference}.` : 'Axis in pixels: this frame has no verified pixel scale.'}
        {axis?.defined_by === 'image_x_default' ? ' The capillary axis was not defined, so the image x axis is used.' : ''}
      </Text>
    </Card>
  );
}
