import { describe, it, expect, vi, afterEach } from 'vitest';
import { fireEvent, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { RunReviewTab } from '../components/portal/RunReviewTab';
import { fmtOffset, moments, nearest, step, valueAt } from '../components/portal/reviewLogic';
import { renderWithMantine } from './helpers';
import type { ReviewBundle } from '../types/runReview';

const T0 = 1_800_000_000;
const spec = (i: number, extra = {}) => ({ id: `raman/s${i}.csv`, t: T0 + 60 * i, utc: new Date((T0 + 60 * i) * 1000).toISOString(), time_basis: 'labspec_acquired',
  arrival_time_only: false, file: `raman/s${i}.csv`, ...extra });
const BUNDLE: ReviewBundle = {
  key: 'r1', run_id: 'r1', experiment_id: 'e1', name: 'Run 1', status: 'ended',
  study: { id: 'SBA15-vs-glass', group: 'SBA-15', revision: 1, title: 't' },
  axis: { from_t: T0, to_t: T0 + 600, from_utc: null, to_utc: null, run_start_t: T0, run_end_t: T0 + 600, clock: 'UTC.' },
  series: { temperature: { label: 'Copper cold-block temperature', unit: '°C', points: Array.from({ length: 61 }, (_, i) => [T0 + 10 * i, 5 - i * 0.05] as [number, number]) },
    pressure: { label: null, unit: 'bar', points: [], reason: 'No reactor pressure was recorded with this run.' }, available: true, reason: null },
  spectra: [spec(1), spec(3), spec(5, { arrival_time_only: true })],
  frames: [{ id: 'images/f4.png', t: T0 + 240, utc: null, time_basis: null, arrival_time_only: false, file: 'images/f4.png' }],
  events: [{ id: 'run:1', t: T0, utc: '', kind: 'started', label: 'started' }],
  automatic: { available: true, found: true, t: T0 + 300, utc: new Date((T0 + 300) * 1000).toISOString(), evidence_id: 'raman/s5.csv',
    bracket_from_utc: new Date((T0 + 180) * 1000).toISOString(), confidence: 'single indicator', flags: [] },
  outcomes: [{ name: 'hydrate onset', evidence: ['raman_spectra'], current: null, history: [] }],
  verdicts: { onset_confirmed: 'Onset confirmed', no_onset: 'No onset through the last usable observation', inconclusive: 'Inconclusive', invalid: 'Invalid for this outcome' },
  actions: { candidate_rejected: 'Automatic candidate rejected (not an outcome)' },
  choices: { detection: { raman: 'Raman-supported detection', optical_candidate: 'Optical candidate', front_entered_fov: 'Front entered the field of view' },
    confidence: { high: 'High', moderate: 'Moderate', low: 'Low' },
    inconclusive: { frost_or_fog: 'Frost or fog on the view', ambiguous_spectra: 'Ambiguous spectra' },
    affects: { detectable_onset: 'Detectable onset', front_propagation_rate: 'Front propagation rate', measured_subcooling: 'Measured subcooling' } },
  sources: [{ source: 'telemetry', label: 'Telemetry', bases: [{ basis: 'Lab Controller host read time (UTC) of each reading', n: 61 }], gaps: 1 },
    { source: 'spectra', label: 'Raman spectra', bases: [{ basis: 'labspec_acquired', n: 2 }, { basis: 'file arrival time only', n: 1 }] }],
  review_status: 'not_reviewed',
};

function stub(reply: unknown, calls: { url: string; init?: RequestInit }[] = []) {
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    calls.push({ url: String(url), init });
    const body = String(url).includes('/evidence/file') ? 'x,y\n1,2\n' : init?.method === 'POST'
      ? { ...BUNDLE, review_status: 'reviewed', outcomes: [{ ...BUNDLE.outcomes[0], current: { outcome: 'hydrate onset', verdict: 'onset_confirmed', reason: 'band rises', links: [], utc: new Date().toISOString(), actor: 'op', study: null }, history: [] }] }
      : reply;
    return { ok: true, status: 200, statusText: '', json: async () => body, text: async () => String(body) } as Response;
  }));
  return calls;
}
const page = (at?: number) => renderWithMantine(
  <MemoryRouter initialEntries={[`/experiments/r1?tab=review${at ? `&at=${at}` : ''}`]}><RunReviewTab recKey="r1" /></MemoryRouter>);

describe('Run Review time helpers', () => {
  it('finds the nearest item, reads a series only near a point, and steps between observations', () => {
    expect(nearest(BUNDLE.spectra, T0 + 170)?.item.id).toBe('raman/s3.csv');
    expect(valueAt(BUNDLE.series.temperature.points, T0 + 12, 30)?.value).toBeCloseTo(4.95);
    expect(valueAt(BUNDLE.series.temperature.points, T0 + 5000, 30)).toBeNull();
    const ms = moments(BUNDLE);
    expect(ms).toEqual([T0, T0 + 60, T0 + 180, T0 + 240, T0 + 300]);
    expect(step(ms, T0 + 60, 1)).toBe(T0 + 180);
    expect(step(ms, T0 + 60, -1)).toBe(T0);
    expect(step(ms, T0 + 300, 1)).toBe(T0 + 300);
    expect(fmtOffset(-12)).toBe('−12 s');
    expect(fmtOffset(125)).toBe('+2 min 05 s');
  });
});

describe('Run Review tab', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('starts at the automatic onset and shows what was recorded at the cursor on one clock', async () => {
    stub(BUNDLE);
    page();
    const tl = await screen.findByTestId('review-timeline');
    expect(tl).toHaveAttribute('data-cursor', (T0 + 300).toFixed(3));
    expect(screen.getByTestId('review-lane-spectra')).toHaveAttribute('data-count', '3');
    expect(screen.getByTestId('review-lane-frames')).toHaveAttribute('data-count', '1');
    expect(screen.queryByTestId('review-panel-pressure')).toBeNull();                 // no reactor pressure: no empty panel
    expect(screen.getByTestId('cursor-spectrum')).toHaveTextContent('raman/s5.csv (+0 s) · timed by file arrival only');
    expect(screen.getByTestId('cursor-frame')).toHaveTextContent('images/f4.png (−1 min 00 s)');
    expect(screen.getByTestId('cursor-temperature')).toHaveTextContent('3.50 °C');
    expect(screen.getByTestId('cursor-pressure')).toHaveTextContent('not recorded');
    expect(screen.getByTestId('review-study')).toHaveTextContent('SBA15-vs-glass · SBA-15');
    expect(screen.getByTestId('review-suggestion')).toHaveTextContent('a suggestion only');
    expect(screen.queryByTestId('review-untimed')).toBeNull();
  });

  it('says which observations have no acquisition time instead of hiding them', async () => {
    stub({ ...BUNDLE, spectra: [...BUNDLE.spectra, spec(9, { t: null, utc: null, id: 'raman/imported.csv' })] });
    page();
    expect(await screen.findByTestId('review-untimed')).toHaveTextContent('1 spectrum');
    expect(screen.getByTestId('review-untimed')).toHaveTextContent('raman/imported.csv');
    expect(screen.getByTestId('review-lane-spectra')).toHaveAttribute('data-count', '3');
  });

  it('the arrow keys step the cursor between observations', async () => {
    stub(BUNDLE);
    page(T0 + 60);
    const tl = await screen.findByTestId('review-timeline');
    fireEvent.keyDown(tl, { key: 'ArrowRight' });
    await waitFor(() => expect(screen.getByTestId('review-timeline')).toHaveAttribute('data-cursor', (T0 + 180).toFixed(3)));
    expect(screen.getByTestId('cursor-spectrum')).toHaveTextContent('raman/s3.csv (+0 s)');
  });

  it('a verdict needs a reason and an evidence link, and is sent with the observation that places it', async () => {
    const calls = stub(BUNDLE);
    page(T0 + 180);
    await screen.findByTestId('review-timeline');
    fireEvent.click(screen.getByTestId('verdict-onset_confirmed'));
    expect(screen.getByTestId('verdict-save')).toBeDisabled();
    fireEvent.change(screen.getByTestId('verdict-reason'), { target: { value: 'band rises and stays' } });
    expect(screen.getByTestId('verdict-save')).toBeDisabled();                       // still no evidence link
    fireEvent.click(screen.getByTestId('link-spectrum'));
    fireEvent.click(screen.getByTestId('link-moment'));
    expect(screen.getByTestId('verdict-links')).toHaveTextContent('spectrum raman/s3.csv');
    expect(screen.getByTestId('verdict-place')).toHaveValue('raman/s3.csv');          // defaults to the observation at the cursor
    expect(screen.getByTestId('verdict-save')).toBeDisabled();                       // how it was detected, confidence and method
    fireEvent.change(screen.getByTestId('verdict-detection'), { target: { value: 'raman' } });
    fireEvent.change(screen.getByTestId('verdict-confidence'), { target: { value: 'high' } });
    fireEvent.change(screen.getByTestId('verdict-method'), { target: { value: 'O-H band ratio' } });
    fireEvent.change(screen.getByTestId('verdict-negative'), { target: { value: 'raman/s1.csv' } });
    expect(screen.getByTestId('verdict-negative').querySelectorAll('option')).toHaveLength(2);   // unknown, or an earlier observation
    fireEvent.click(screen.getByTestId('verdict-save'));
    await waitFor(() => expect(screen.getByTestId('outcome-current')).toHaveTextContent('Onset confirmed'));
    const sent = JSON.parse(String(calls.find((c) => c.init?.method === 'POST')!.init!.body));
    expect(sent).toEqual({ outcome: 'hydrate onset', verdict: 'onset_confirmed', reason: 'band rises and stays', onset_observation: 'raman/s3.csv',
      last_negative_observation: 'raman/s1.csv', detection: 'raman', confidence: 'high', method: 'O-H band ratio',
      links: [{ kind: 'spectrum', id: 'raman/s3.csv' }, { kind: 'moment', t: T0 + 180, label: 'telemetry' }] });
    expect(screen.getByTestId('review-status')).toHaveTextContent('Reviewed');
  });

  it('no onset needs an explicit confirmation; a rejected candidate is its own record and needs no link', async () => {
    const calls = stub(BUNDLE);
    page(T0 + 300);
    await screen.findByTestId('review-timeline');
    fireEvent.click(screen.getByTestId('verdict-no_onset'));
    fireEvent.change(screen.getByTestId('verdict-reason'), { target: { value: 'nothing through s5' } });
    expect(screen.getByTestId('verdict-save')).toBeDisabled();
    fireEvent.click(screen.getByTestId('verdict-confirm-no-onset'));
    expect(screen.getByTestId('verdict-save')).toBeEnabled();                        // the last usable observation is linked for us
    fireEvent.click(screen.getByTestId('verdict-candidate_rejected'));
    fireEvent.change(screen.getByTestId('verdict-category'), { target: { value: 'frost_or_fog' } });
    fireEvent.change(screen.getByTestId('verdict-reason'), { target: { value: 'frost on the window' } });
    fireEvent.click(screen.getByTestId('verdict-save'));
    await waitFor(() => expect(calls.some((c) => c.init?.method === 'POST')).toBe(true));
    const sent = JSON.parse(String(calls.find((c) => c.init?.method === 'POST')!.init!.body));
    expect(sent).toMatchObject({ verdict: 'candidate_rejected', candidate_observation: 'raman/s5.csv', category: 'frost_or_fog' });
  });

  it('shows humidity, purge flow and block temperature with gaps, the time basis of each source, and legacy records as needs review', async () => {
    const legacy = { outcome: 'hydrate onset', verdict: 'onset_confirmed' as const, reason: 'old', links: [], utc: new Date(T0 * 1000).toISOString(), actor: 'op', study: null };
    stub({ ...BUNDLE, review_status: 'needs_review',
      series: { ...BUNDLE.series, temperature: { ...BUNDLE.series.temperature, gaps: [[T0 + 200, T0 + 400]] },
        extra: [{ key: 'humidity', channel: 'enclosure_rh_pct', label: 'Enclosure relative humidity', unit: '%', points: [[T0, 20], [T0 + 300, 35]], gaps: [] },
          { key: 'purge_flow', channel: 'purge_slpm', label: 'Dry-air purge flow', unit: 'SLPM', points: [[T0, 0], [T0 + 300, 1.2]], gaps: [] }] },
      events: [...BUNDLE.events, { id: 'run:2', t: T0 + 120, utc: '', kind: 'purge_command', label: 'purge command', category: 'purge' }],
      outcomes: [{ ...BUNDLE.outcomes[0], current: legacy, history: [legacy], needs_review: ['how the onset was detected'] }] });
    page(T0 + 300);
    await screen.findByTestId('review-timeline');
    expect(screen.getByTestId('review-panel-humidity')).toHaveTextContent('Enclosure relative humidity (%)');
    expect(screen.getByTestId('review-panel-purge_flow')).toBeInTheDocument();
    expect(screen.getByTestId('review-lane-purge')).toHaveAttribute('data-count', '1');
    expect(screen.getAllByTestId('review-gap')).toHaveLength(1);
    expect(screen.getByTestId('cursor-humidity')).toHaveTextContent('35.00 %');
    expect(screen.getByTestId('review-sources')).toHaveTextContent('file arrival time only (1)');
    expect(screen.getByTestId('review-status')).toHaveTextContent('Needs review');
    expect(screen.getByTestId('outcome-needs-review')).toHaveTextContent('how the onset was detected');
  });

  it('a run with nothing timed says so', async () => {
    stub({ ...BUNDLE, axis: { ...BUNDLE.axis, from_t: null, to_t: null }, automatic: null });
    page();
    expect(await screen.findByTestId('review-empty')).toBeInTheDocument();
  });
});
