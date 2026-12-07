/** Saved-evidence review: what the operator sees on a frame and a spectrum. */
import { describe, it, expect } from 'vitest';
import { screen } from '@testing-library/react';
import { renderWithMantine } from './helpers';
import { FrameViewer } from '../components/evidence/FrameViewer';
import { SpectrumView } from '../components/evidence/SpectrumView';
import { describe as describeItem } from '../components/portal/logic';
import type { EvidenceObservation, TimelineItem } from '../types/portal';

const mark = (id: number, kind: 'candidate_onset' | 'front_position', x: number, y: number): EvidenceObservation => ({
  id, evidence_id: 'images/a.png', run_id: 'r', kind, status: 'operator_marked', data: { x_px: x, y_px: y, image_width_px: 640, image_height_px: 480 },
  note: null, assignment: null, created_utc: '', actor: null, reviewed_utc: null, reviewed_by: null, open_link: '',
});
const peak = (id: number, status: EvidenceObservation['status'], cm1: number, assignment: string | null = null): EvidenceObservation => ({
  id, evidence_id: 'raman/a.csv', run_id: 'r', kind: 'peak', status, data: { position_cm1: cm1, intensity: 10, view: 'raw', origin: 'manual' },
  note: null, assignment, created_utc: '', actor: null, reviewed_utc: null, reviewed_by: null, open_link: '',
});

describe('FrameViewer', () => {
  it('shows marks at their pixel coordinates and NO scale bar for an uncalibrated frame', () => {
    renderWithMantine(<FrameViewer src="x.png" alt="frame" width={640} height={480} calibration={null} observations={[mark(1, 'candidate_onset', 120.5, 80), mark(2, 'front_position', 300, 200)]} />);
    expect(screen.getByTestId('mark-candidate_onset')).toHaveAttribute('data-x', '120.5');
    expect(screen.getByTestId('mark-front_position')).toHaveAttribute('data-y', '200');
    expect(screen.queryByTestId('scale-bar')).toBeNull();
  });
  it('draws a scale bar only when the pixel scale is verified', () => {
    const cal = { um_per_px: 2, um_per_px_sigma: 0.1, reference: 'stage micrometer' };
    renderWithMantine(<FrameViewer src="x.png" alt="frame" width={640} height={480} calibration={cal} observations={[]} />);
    expect(screen.getByTestId('scale-bar')).toHaveTextContent(/µm|mm/);
  });
  it('is read-only without onPlace and does not offer a crosshair', () => {
    renderWithMantine(<FrameViewer src="x.png" alt="frame" width={64} height={48} calibration={null} observations={[]} />);
    expect(screen.getByTestId('frame-viewer').style.cursor).toBe('default');
  });
});

describe('SpectrumView', () => {
  const raw = { x: [2800, 2850, 2900, 2950, 3000], y: [1, 2, 9, 2, 1] };
  it('plots raw or processed values in Raman shift and keeps the three marker states apart', () => {
    renderWithMantine(<SpectrumView raw={raw} processed={{ x: raw.x, y: [0, 1, 8, 1, 0] }} view="processed" showReference={false}
      markers={[peak(1, 'manual', 2900), peak(2, 'suggested', 2950), peak(3, 'confirmed', 2850, 'band A')]} />);
    expect(screen.getByTestId('raman-plot')).toHaveAttribute('data-view', 'processed');
    expect(screen.getByTestId('peak-manual')).toBeInTheDocument();
    expect(screen.getByTestId('peak-suggested')).toBeInTheDocument();
    expect(screen.getByTestId('peak-confirmed')).toHaveTextContent('band A');
    expect(screen.getByText('Raman shift (cm⁻¹)')).toBeInTheDocument();
  });
  it('draws reference bands only when asked', () => {
    const { rerender } = renderWithMantine(<SpectrumView raw={{ x: [2890, 2900, 2910, 2920, 2930], y: [1, 5, 2, 5, 1] }} view="raw" markers={[]} showReference={false} />);
    expect(screen.queryAllByTestId('reference-band')).toHaveLength(0);
    rerender(<SpectrumView raw={{ x: [2890, 2900, 2910, 2920, 2930], y: [1, 5, 2, 5, 1] }} view="raw" markers={[]} showReference />);
    expect(screen.queryAllByTestId('reference-band').length).toBeGreaterThan(0);
  });
});

describe('timeline wording for evidence', () => {
  it('links to the chart only for aligned evidence', () => {
    const base = { ts_utc: '2026-03-03T10:00:00Z', source: 'review', step_index: null } as const;
    const aligned: TimelineItem = { ...base, kind: 'evidence_imported', detail: { file: 'images/a.png', evidence_kind: 'image', source: 'file_import', acquired_utc: null, open_link: '/experiments/r?tab=evidence&item=a', chart_link: '/thermal?run=r' } };
    const plain: TimelineItem = { ...aligned, detail: { ...aligned.detail, chart_link: null } };
    expect(describeItem(aligned).link).toBe('/thermal?run=r');
    expect(describeItem(plain).link).toBeUndefined();
    expect(describeItem(plain).text).toMatch(/time alignment unknown/);
    expect(describeItem(plain).itemLink).toContain('tab=evidence');
  });
});
