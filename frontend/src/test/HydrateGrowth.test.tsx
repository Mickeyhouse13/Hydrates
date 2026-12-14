import { describe, it, expect, vi, beforeEach } from 'vitest';
import { fireEvent, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { renderWithMantine } from './helpers';
import { eligibilityFixture } from './eligibilityFixture';
import { HydrateGrowth } from '../pages/HydrateGrowth';
import { axisTicks, sameInputs } from '../utils/frontAnalysis';
import { portalApi } from '../utils/portalApi';
import type { FrontAnalysisInputs } from '../types/portal';

vi.mock('../utils/portalApi', () => ({ portalApi: { list: vi.fn(), evidence: vi.fn(), computeFront: vi.fn(), frontAnalyses: vi.fn(), saveFront: vi.fn(), eligibility: vi.fn(), evidenceUrl: (_k: string, f: string) => `/e/${f}` } }));
vi.mock('../hooks/auth', () => ({ useAuth: () => ({ canWrite: true, readOnlyHint: '' }) }));
vi.mock('../utils/api', async () => ({ ...(await vi.importActual<typeof import('../utils/api')>('../utils/api')), get: vi.fn(async () => ({})) }));

const CAL = { um_per_px: 2.5, um_per_px_sigma: 0.05, reference: 'stage micrometer' };
const frame = (i: number) => ({ id: `images/f${i}.png`, kind: 'image', file: `images/f${i}.png`, original_filename: `f${i}.png`, acquired_utc: `2026-03-03T10:00:0${i}Z`,
  dimensions: { width_px: 400, height_px: 100 }, calibration: CAL, observations: [{ id: i, evidence_id: `images/f${i}.png`, kind: 'front_position', data: { x_px: 40 * i, y_px: 50 } }] });
const inputs = (over: Partial<FrontAnalysisInputs> = {}): FrontAnalysisInputs => ({ mark_ids: [1, 2, 3], onset_mark_id: null, axis: { origin: { x_px: 0, y_px: 50 }, through: { x_px: 400, y_px: 50 } },
  interval: null, shared_reference: true, note: null, ...over });
const result = { axis: { defined_by: 'operator_points', origin: { x_px: 0, y_px: 50 }, direction: { x_px: 400, y_px: 50 } }, time_zero: { source: 'first_included_frame', acquired_utc: '2026-03-03T10:00:01Z' },
  interval: { t_from_s: 0, t_to_s: 2 }, shared_reference_declared: true,
  points: [1, 2, 3].map((i) => ({ observation_id: i, evidence_id: `images/f${i}.png`, frame_file: `images/f${i}.png`, acquired_utc: null, t_s: i - 1, x_px: 40 * i, y_px: 50, position_px: 40 * i, position_um: 100 * i,
    usable_time: true, in_fit: true, residual_px: 0, residual_um: 0, exclusion_reason: null, calibration: CAL })),
  fit: { available: true, n: 3, v_px_s: 40, sigma_fit_px_s: 0, intercept_px: 40, resid_rms_px: 0, r2: 1 },
  physical: { available: true, v_um_s: 100, sigma_fit_um_s: 0, sigma_cal_um_s: 2, sigma_total_um_s: 2, ci95_halfwidth_um_s: 25, um_per_px: 2.5, um_per_px_sigma: 0.05, calibration_reference: 'stage micrometer' } };
const savedOne = (id: number, i = inputs()) => ({ id, run_id: 'r1', experiment_id: 'e1', created_utc: '2026-03-04T09:00:00Z', actor: null, inputs: i, result, computed_utc: '', open_link: '', conditions: null });

const open = (url: string, runKey: string | null = null) => renderWithMantine(<MemoryRouter initialEntries={[url]}><HydrateGrowth frames={[]} runKey={runKey} /></MemoryRouter>);

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(portalApi.list).mockResolvedValue({ ok: true, data: { runs: [{ key: 'r1', title: 'Run 1', run_id: 'r1' }], total: 1 } } as never);
  vi.mocked(portalApi.evidence).mockResolvedValue({ ok: true, data: { evidence: [frame(1), frame(2), frame(3)] } } as never);
  vi.mocked(portalApi.computeFront).mockResolvedValue({ ok: true, data: { result } } as never);
  vi.mocked(portalApi.frontAnalyses).mockResolvedValue({ ok: true, data: { analyses: [savedOne(4, inputs({ mark_ids: [1, 2] })), savedOne(5)] } } as never);
  const e = eligibilityFixture();
  e.analyses[1] = { ...e.analyses[1], analysis_id: 5 };
  vi.mocked(portalApi.eligibility).mockResolvedValue({ ok: true, data: e } as never);
});

describe('Hydrate Growth', () => {
  it('opens on the run in focus and its newest saved front fit, with the models behind Reference Models', async () => {
    open('/hydrate', 'r1');
    await waitFor(() => expect(screen.getByTestId('ra-showing')).toHaveTextContent('Showing saved analysis #5'));
    expect(screen.getByTestId('ra-rate')).toHaveTextContent('100.00 ± 2.00 µm/s');
    expect((screen.getByTestId('ra-shared') as HTMLInputElement).checked).toBe(true);
    expect(screen.queryByText('Equilibrium Calculator')).toBeNull();
    fireEvent.click(screen.getByText('Reference Models'));
    await waitFor(() => expect(screen.getByText('Equilibrium Calculator')).toBeInTheDocument());
    expect(screen.getByTestId('growth-reference-note')).toHaveTextContent('Nothing here is a measured front');
  });

  it('still opens the analysis an address names, and the earlier estimates address', async () => {
    const a = open('/hydrate?view=run-analysis&run=r1&analysis=4');
    await waitFor(() => expect(screen.getByTestId('ra-showing')).toHaveTextContent('#4'));
    a.unmount();
    open('/hydrate?view=estimates');
    expect(screen.getByText('Equilibrium Calculator')).toBeInTheDocument();
  });

  it('shows the shared eligibility verdict beside the fit, and says when the screen differs from the fit it judged', async () => {
    open('/hydrate?run=r1');
    await waitFor(() => expect(screen.getByTestId('ra-eligibility-status')).toHaveTextContent('not eligible'));
    expect(screen.getByTestId('ra-eligibility-reason')).toHaveTextContent('CALIBRATION_MISSING');
    await waitFor(() => expect(screen.getByTestId('ra-eligibility-basis')).not.toHaveTextContent('not what is shown above'));
    expect(screen.getByTestId('ra-eligibility-basis')).toHaveTextContent('#5');
    expect(screen.getByTestId('ra-eligibility-basis')).toHaveTextContent('eligibility-3');
    fireEvent.click(screen.getAllByTestId('ra-include')[0]);
    expect(screen.getByTestId('ra-showing')).toHaveTextContent('these changes are not saved');
    expect(screen.getByTestId('ra-eligibility-basis')).toHaveTextContent('not what is shown above');
  });

  it('draws the mark and a µm axis on the frame, and a chart point selects its frame', async () => {
    open('/hydrate?run=r1');
    await waitFor(() => expect(screen.getByTestId('ra-frame-axis')).toHaveAttribute('data-unit', 'µm'));
    expect(screen.getByTestId('ra-frame-count')).toHaveTextContent('1 of 3');
    expect(screen.getByTestId('mark-front_position')).toHaveAttribute('data-x', '40');
    fireEvent.click(screen.getAllByTestId('front-point')[2]);
    expect(screen.getByTestId('ra-frame-count')).toHaveTextContent('3 of 3');
    expect(screen.getByTestId('ra-frame-position')).toHaveTextContent('front at 300.0 µm along the axis');
    expect(screen.getByTestId('ra-frame-in-fit')).toHaveTextContent('in the fit');
  });
});

describe('axisTicks', () => {
  const axis = { defined_by: 'operator_points' as const, origin: { x_px: 100, y_px: 50 }, direction: { x_px: 200, y_px: 50 } };
  it('counts µm from the axis origin, both ways, only with a pixel scale', () => {
    const t = axisTicks(axis, 400, 100, 2.5)!;
    expect(t.unit).toBe('µm');
    expect([t.from.x, t.to.x]).toEqual([0, 400]);
    const zero = t.ticks.find((k) => k.label === '0')!, next = t.ticks.find((k) => k.label === '200')!;
    expect(zero.x).toBeCloseTo(100);
    expect(next.x).toBeCloseTo(180);                              // 200 µm / 2.5 µm per px
    expect(axisTicks(axis, 400, 100, null)!.unit).toBe('px');
  });
  it('treats the default axis direction as a vector', () => {
    const t = axisTicks({ defined_by: 'image_x_default', origin: { x_px: 0, y_px: 0 }, direction: { x_px: 1, y_px: 0 } }, 400, 100, null)!;
    expect(t.to.x).toBeCloseTo(400);
  });
});

it('sameInputs ignores the note and the order of marks', () => {
  expect(sameInputs(inputs(), inputs({ mark_ids: [3, 1, 2], note: 'x' }))).toBe(true);
  expect(sameInputs(inputs(), inputs({ interval: { t_from_s: 1 } }))).toBe(false);
});
