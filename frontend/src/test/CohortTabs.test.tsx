import { describe, it, expect, vi, afterEach } from 'vitest';
import { fireEvent, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { RunList } from '../components/portal/RunList';
import { CompareMyRuns } from '../components/comparison/CompareMyRuns';
import { renderWithMantine } from './helpers';
import type { PortalRow } from '../types/portal';

const st = (status: 'eligible' | 'not_eligible' | 'needs_review', codes: string[] = [], first_reason: string | null = null) => ({ status, codes, first_reason });
const ROW: PortalRow = {
  key: 'r1', run_id: 'r1', experiment_id: 'e1', title: 'Baseline 1', date_utc: '2026-12-09T00:00:00Z', protocol: null, source_mode: 'LAB_CONTROLLER',
  source_revision: 1, source_label: 'Lab Controller', status: 'ended', legacy: false, evidence: { images: 0, raman: 8 }, needs_review: false,
  review_status: 'reviewed', capillary: { id: 'GL-01', coating: 'bare glass', cycle: 2, kind: 'capillary' },
  eligibility: { rule_version: 'eligibility-2', cohort: true, cohort_codes: [], simulated: false, results: {
    detectable_onset: st('eligible'), front_propagation_rate: st('not_eligible', ['NO_FRONT_ANALYSIS'], 'no saved front analysis'),
    measured_subcooling: st('not_eligible', ['PRESSURE_NOT_VERIFIED'], 'pressure is not verified') } },
};
const SUMMARY = { rule_version: 'eligibility-2', runs: 1, capillaries: 1, in_cohort: 1, results: {
  detectable_onset: { eligible: 1, not_eligible: 0, needs_review: 0 }, front_propagation_rate: { eligible: 0, not_eligible: 1, needs_review: 0 },
  measured_subcooling: { eligible: 0, not_eligible: 1, needs_review: 0 } } };
const CMR = {
  gas: 'CO2', study: null, tolerances: { subcooling_k: 1, pressure_bar: 2 }, include_simulated: false, eligibility_rule: 'eligibility-2',
  cohort_rule: 'completed, reviewed runs from experimental sources', km_note: 'midpoint approximation', note: 'Uncoated is bare glass.',
  groups: [
    { class: 'uncoated', coatings: ['bare glass'], n_runs: 3, n_capillaries: 2, onset: { events: 2, censored: 1, groups: [] },
      front_rate: { n: 2, mean_um_s: 1.5, sd_um_s: 0.2, runs: [] }, conditions: { hold_subcooling_k: [2, 2.4], pressure_bar: [26.4, 26.6] } },
    { class: 'coated', coatings: ['SBA-15'], n_runs: 1, n_capillaries: 1, onset: { events: 1, censored: 0, groups: [] },
      front_rate: { n: 0, mean_um_s: null, sd_um_s: null, runs: [] }, conditions: { hold_subcooling_k: null, pressure_bar: null } },
  ],
  excluded: [{ run_id: 'r9', name: 'Frosted', result: 'detectable onset', reason: 'Run Review verdict inconclusive (frost or fog)', codes: ['REVIEW_INCONCLUSIVE'] }],
  log_rank: [], guards: ['uncoated: 3 runs on 2 capillaries; repeated cycles on one capillary are related observations'],
};

function stub(urls: string[] = []) {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const u = String(url); urls.push(u);
    const body = u.includes('/api/portal/runs') ? { runs: [ROW], total: 1, summary: SUMMARY }
      : u.includes('/api/capillaries') ? { capillaries: [{ id: 'GL-01', label: 'bare glass' }, { id: 'SBA15-01', label: 'SBA-15' }] }
      : u.includes('/api/studies') ? { studies: [] } : u.includes('compare-my-runs') ? CMR : {};
    return { ok: true, status: 200, statusText: '', json: async () => body, text: async () => JSON.stringify(body) } as Response;
  }));
  return urls;
}

describe('Cohort tabs', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('the run list shows capillary, coating, cycle and each result under the shared rule, and filters by capillary', async () => {
    const urls = stub();
    renderWithMantine(<MemoryRouter><RunList selectedKey={null} highlight={null} onRows={() => {}} refreshToken={0} /></MemoryRouter>);
    expect(await screen.findByTestId('row-capillary')).toHaveTextContent('GL-01 · bare glass · cycle 2');
    expect(screen.getByTestId('row-elig-detectable_onset')).toHaveAttribute('data-status', 'eligible');
    expect(screen.getByTestId('row-elig-measured_subcooling')).toHaveAttribute('data-status', 'not_eligible');
    expect(screen.getByTestId('row-elig-front_propagation_rate')).toHaveAttribute('href', '/experiments/r1?tab=review');
    expect(screen.getByTestId('cohort-summary')).toHaveTextContent('1 run on 1 capillary; 1 in the study cohort');
    expect(urls.some((u) => u.includes('eligibility=true'))).toBe(true);
    fireEvent.click(screen.getByTestId('filter-capillary'));
    fireEvent.click(await screen.findByText('GL-01 (bare glass)'));
    await waitFor(() => expect(urls.some((u) => u.includes('capillary=GL-01'))).toBe(true));
  });

  it('Compare My Runs shows uncoated and coated groups with runs, capillaries, outcomes, conditions and every exclusion', async () => {
    const urls = stub();
    renderWithMantine(<MemoryRouter><CompareMyRuns /></MemoryRouter>);
    const un = await screen.findByTestId('cmr-group-uncoated');
    expect(un).toHaveTextContent('bare glass');
    expect(un.querySelector('[data-testid="cmr-runs"]')).toHaveTextContent('3');
    expect(un.querySelector('[data-testid="cmr-capillaries"]')).toHaveTextContent('2');
    expect(un).toHaveTextContent('2 / 1');
    expect(un).toHaveTextContent('1.50 ± 0.20 (SD) µm/s, n 2');
    expect(screen.getByTestId('cmr-group-coated')).toHaveTextContent('none eligible');
    expect(screen.getByTestId('cmr-excluded')).toHaveTextContent('REVIEW_INCONCLUSIVE');
    expect(urls.some((u) => u.includes('subcooling_tolerance_k=1') && u.includes('include_simulated=false'))).toBe(true);
    fireEvent.click(screen.getByTestId('cmr-simulated'));
    await waitFor(() => expect(urls.some((u) => u.includes('include_simulated=true'))).toBe(true));
  });
});
