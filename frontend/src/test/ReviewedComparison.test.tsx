import { describe, it, expect, vi, afterEach } from 'vitest';
import { fireEvent, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { ReviewedComparison } from '../components/kinetics/ReviewedComparison';
import { renderWithMantine } from './helpers';

const KM = { steps: [{ t: 900, s: 0, lo: 0, hi: 1, n_risk: 1, events: 1 }], censored_times: [], median_s: 900, median_ci_s: [600, null], median_range_s: [600, 1200] };
const RUN = { run_id: 'r1', name: 'Run 1', verdict: 'onset_confirmed', reason: '3150 band rises', reviewed_by: 'op', reviewed_utc: '2026-12-09T10:00:00Z',
  induction_s: 1200, induction_bracket_s: [600, 1200], bracket_width_s: 600, observed_without_onset_s: null, hold_subcooling_k: 2.2, pressure_bar: 26.5,
  pressure_source: 'measured', capillary: 'SBA15-01', cycle: 1, study: null, study_group: null, evidence_links: [{ kind: 'spectrum', id: 'raman/a.csv' }],
  t_enter_utc: null, induction_note: null };
const GROUP = { group: 'SBA-15', coating: 'SBA-15', subcooling_bin_k: [2, 3], pressure_bin_bar: [26, 28], pressure_range_bar: [26.5, 26.5], factors: null,
  n: 1, events: 1, censored: 0, run_ids: ['r1'], km: KM,
  exponential: { events: 1, lambda: 1 / 900, lambda_ci: [1e-4, 1e-2], mean_s: 900, mean_ci: [300, 9000], method: 'x' },
  weibull: { events: 1, k: null, k_ci: [null, null], note: '' }, n_without_length: 1, subcooling_range_k: [2.2, 2.2], lower_bound_runs: 0, planning: null,
  runs: [RUN], bracket_width_s: { max: 600, median: 600 }, thermal_history: { hold_subcooling_k: [2.2, 2.2], n_lower_bound: 0 } };
const REPLY = { gas: 'CO2', group_by: 'coating', subcooling_bin_k: 1, pressure_bin_bar: 2, include: 'auto', method: 'm', outcome: 'hydrate onset', study: null,
  source: 'Run Review verdicts only', n_reviewed_used: 1, groups: [GROUP], log_rank: [], cnt_trend: {},
  guards: ['SBA-15: 1 event(s); rates and shapes from fewer than 3 events are very uncertain'],
  excluded: [{ run_id: 'r2', reason: 'reviewer: inconclusive: gap across the window' }, { run_id: 'r3', reason: 'not reviewed' }],
  notes: ['Only reviewed verdicts enter.'] };

function stub() {
  const urls: string[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    urls.push(String(url));
    const body = String(url).includes('/api/studies') ? { studies: [{ id: 'SBA15-vs-glass', title: 't' }] } : REPLY;
    return { ok: true, status: 200, statusText: '', json: async () => body, text: async () => JSON.stringify(body) } as Response;
  }));
  return urls;
}

describe('Reviewed induction-time comparison', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('shows which runs entered each group, the counts, the uncertainty and every exclusion with its reason', async () => {
    stub();
    renderWithMantine(<MemoryRouter><ReviewedComparison /></MemoryRouter>);
    expect(await screen.findByTestId('rc-summary')).toHaveTextContent('1 reviewed run entered 1 group; 2 left out');
    expect(screen.getByTestId('rc-events')).toHaveTextContent('1');
    expect(screen.getByTestId('rc-censored')).toHaveTextContent('0');
    expect(screen.getByTestId('rc-group')).toHaveTextContent('SBA-15 · ΔT 2–3 K · 26–28 bar');
    expect(screen.getByTestId('rc-guards')).toHaveTextContent('fewer than 3 events');
    expect(screen.getByTestId('rc-excluded')).toHaveTextContent('reviewer: inconclusive: gap across the window');
    expect(screen.getByTestId('rc-excluded')).toHaveTextContent('not reviewed');
    expect(screen.getByTestId('rc-no-logrank')).toBeInTheDocument();
    expect(screen.queryByTestId('rc-group-runs')).toBeNull();
    fireEvent.click(screen.getByTestId('rc-group-toggle'));
    expect(screen.getByTestId('rc-group-runs')).toHaveTextContent('3150 band rises');
    expect(screen.getByTestId('rc-group-runs')).toHaveTextContent('1 evidence link');
  });

  it('sends the chosen grouping factors and study', async () => {
    const urls = stub();
    renderWithMantine(<MemoryRouter><ReviewedComparison /></MemoryRouter>);
    await screen.findByTestId('rc-summary');
    fireEvent.click(screen.getByTestId('rc-factor-cycle'));
    fireEvent.click(screen.getByTestId('rc-factor-gas'));
    await waitFor(() => expect(urls.some((u) => u.includes('group_by=gas%2Ccoating%2Ccycle'))).toBe(true));
    await waitFor(() => expect((screen.getByTestId('rc-study') as HTMLSelectElement).options.length).toBe(3));
    fireEvent.change(screen.getByTestId('rc-study'), { target: { value: 'SBA15-vs-glass' } });
    await waitFor(() => expect(urls.some((u) => u.includes('study=SBA15-vs-glass'))).toBe(true));
  });
});
