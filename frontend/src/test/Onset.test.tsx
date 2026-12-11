/** Hydrate onset: the run's card (headline numbers, indicator plot, review), the depth-scan marker, the coated/uncoated
 *  comparison and the capillary picker. */
import { describe, it, expect, vi, afterEach } from 'vitest';
import { fireEvent, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { renderWithMantine } from './helpers';
import { OnsetCard } from '../components/evidence/OnsetCard';
import { OnsetComparison } from '../components/portal/OnsetComparison';
import { CapillaryPicker } from '../components/CapillaryPicker';
import { DepthScanHeatmap } from '../components/evidence/DepthScanHeatmap';
import { InductionStatistics } from '../components/portal/InductionStatistics';

const T0 = 1_800_000_000;
const oh = (i: number, ratio: number, baseline: boolean) => ({ t: T0 + i * 60, evidence_id: `raman/s${i}.csv`, ratio, z: (ratio - 0.6) / 0.09, peak: ratio > 1, baseline });
const track = {
  key: 'site:A', label: 'LabSpec site A', n_spectra: 8,
  indicators: {
    oh_ratio: { n: 8, status: 'onset', baseline_n: 3, baseline: 'spectra taken before the run entered the hydrate stability zone', baseline_median: 0.6, noise_scale: 0.09,
      series: [0.6, 0.62, 0.58, 0.61, 0.6, 1.5, 1.7, 1.8].map((r, i) => oh(i, r, i < 3)) },
    co2: { n: 0, status: 'no CO₂ spectra at this location', series: [] },
  },
  onset: { t: T0 + 300, evidence_id: 'raman/s5.csv', bracket_from_t: T0 + 240, indicator: 'oh_ratio', confidence: 'corroborated', corroborated_by: ['O-H band at 3080-3200 cm⁻¹ appeared'] },
};
const result = (over: Record<string, unknown> = {}) => ({
  run_id: 'r1', experiment_id: 'e1', name: 'Run 1',
  capillary: { registry_id: 'SBA15-01', coating: 'SBA-15', pore_size_nm: 7.8, cycle: 2, coating_label: 'SBA-15' },
  conditions: { gas: 'CO2', gas_recorded: 'CO2', pressure: { bar_abs: 26.5, source: 'measured upstream pressure (median over the run)', n: 10 },
    t_eq_c: 6.22, t_enter: T0 + 150, t_enter_utc: new Date((T0 + 150) * 1000).toISOString(), reasons: [], temperature_label: 'Copper cold-block temperature' },
  confinement: { shift_k: 4.4, shift_range_k: [2.2, 8.7], t_eq_pore_c: 1.8, basis: 'Gibbs-Thomson ESTIMATE' },
  auto: { method: 'raman-onset-v1', found: true, t: T0 + 300, evidence_id: 'raman/s5.csv', track: 'LabSpec site A', confidence: 'corroborated', flags: [] },
  review: null, reviews: [],
  final: { source: 'automatic', found: true, censored: false, t: T0 + 300, utc: new Date((T0 + 300) * 1000).toISOString(), bracket_from_t: T0 + 240,
    bracket_from_utc: new Date((T0 + 240) * 1000).toISOString(), evidence_id: 'raman/s5.csv', confidence: 'corroborated',
    induction_s: 150, induction_bracket_s: [90, 150], temperature_c: 3.1, subcooling_k: 3.12, subcooling_vs_pore_k: -1.28 },
  tracks: [track],
  thresholds: { z_on: 4, persist: 2, min_baseline: 3, oh_floor_rel: 0.15, oh_peak_snr: 5, co2_split_cm1: [1280, 1384.5] },
  last_spectrum_utc: null, ...over,
});

function stub(routes: Record<string, unknown>) {
  const calls: { url: string; body?: unknown }[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    calls.push({ url: String(url), body: init?.body ? JSON.parse(String(init.body)) : undefined });
    const hit = Object.keys(routes).find((k) => String(url).includes(k));
    return { ok: !!hit, status: hit ? 200 : 404, statusText: hit ? 'OK' : 'Not Found', json: async () => (hit ? routes[hit] : {}) } as Response;
  }));
  return calls;
}
const at = (path: string, el: React.ReactElement) => renderWithMantine(<MemoryRouter initialEntries={[path]}>{el}</MemoryRouter>);

describe('Hydrate onset', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('induction statistics: Kaplan-Meier with censor ticks, "not reached" medians, log-rank and the guards', async () => {
    const km = (steps: [number, number][], cens: number[], median: number | null) => ({
      steps: steps.map(([t, s]) => ({ t, n_risk: 3, events: 1, s, lo: Math.max(0, s - 0.2), hi: Math.min(1, s + 0.2), se: 0.1 })),
      censored_times: cens, median_s: median, median_ci_s: [median, null], median_range_s: [median, median] });
    const grp = (group: string, k: ReturnType<typeof km>, ev: number, ce: number, extra = {}) => ({
      group, coating: group, subcooling_bin_k: [3, 4], n: ev + ce, events: ev, censored: ce, run_ids: [], km: k,
      exponential: { events: ev, lambda: 1 / 1200, lambda_ci: [1 / 4000, 1 / 500], mean_s: 1200, mean_ci: [500, 4000], method: 'm' },
      weibull: { events: ev, k: null, k_ci: [null, null], note: 'too few events' }, n_without_length: 0, subcooling_range_k: [3.1, 3.4],
      lower_bound_runs: 0, planning: { runs_needed_for_20pct: 97, events_needed: 96 }, ...extra });
    const stats = {
      gas: 'CO2', group_by: 'coating', subcooling_bin_k: 1, include: 'auto', method: 'raman-onset-v1', cnt_trend: {}, excluded: [], notes: ['n1'],
      groups: [grp('bare glass', km([[600, 0.75], [1200, 0.5]], [3600, 3600], 1200), 2, 2, { j_v_m3_s: 5.3e6 }),
               grp('SBA-15', km([[120, 0.67]], [3600, 3600], null), 1, 2)],
      log_rank: [{ subcooling_bin_k: [3, 4], chi2: 4.1, df: 1, p: 0.043, groups: [{ group: 'bare glass', observed: 2, expected: 2.6 }, { group: 'SBA-15', observed: 1, expected: 0.4 }], pairwise: [] }],
      guards: ['SBA-15: 1 event(s); rates and shapes from fewer than 3 events are very uncertain'] };
    stub({ '/api/onset/statistics': stats });
    renderWithMantine(<InductionStatistics />);
    fireEvent.click(screen.getByTestId('stats-load'));
    await waitFor(() => expect(screen.getByTestId('km-plot')).toBeInTheDocument());
    expect(screen.getAllByTestId('km-group')).toHaveLength(2);
    expect(screen.getAllByTestId('km-censor')).toHaveLength(4);
    expect(screen.getByTestId('stats-table')).toHaveTextContent('not reached');
    expect(screen.getByTestId('stats-table')).toHaveTextContent('5.30e+6');
    expect(screen.getByTestId('stats-logrank')).toHaveTextContent('χ² = 4.10, 1 df, p = 0.043');
    expect(screen.getByTestId('stats-guards')).toHaveTextContent('fewer than 3 events');
    expect(String(vi.mocked(fetch).mock.calls[0][0])).toContain('subcooling_bin_k=1');
  });

  it('shows the onset, induction time, subcooling and the pore estimate, and plots the O-H indicator', async () => {
    const seen: (string | null)[] = [];
    stub({ '/api/onset/runs/r1': result() });
    at('/raman-microscope?run=r1', <OnsetCard onOnset={(id) => seen.push(id)} />);
    await waitFor(() => expect(screen.getByTestId('onset-status')).toHaveTextContent('Onset · corroborated'));
    expect(screen.getByTestId('onset-induction')).toHaveTextContent('between');
    expect(screen.getByTestId('onset-subcooling')).toHaveTextContent('3.12 K');
    expect(screen.getByTestId('onset-capillary')).toHaveTextContent('SBA-15');
    expect(screen.getByTestId('onset-capillary')).toHaveTextContent('use 2');
    expect(screen.getByTestId('onset-confinement')).toHaveTextContent('ESTIMATED 4.4 K lower');
    expect(screen.getByTestId('onset-plot')).toHaveAttribute('data-points', '8');
    expect(screen.getByTestId('onset-bracket')).toBeInTheDocument();
    expect(screen.getByTestId('onset-zone-line')).toBeInTheDocument();
    expect(screen.getByTestId('onset-threshold')).toHaveTextContent('z = 4');
    expect(seen.at(-1)).toBe('raman/s5.csv');
  });

  it('says censored when there is no onset, and a rejected or undecidable run is inconclusive, never censored', async () => {
    const censored = result({ auto: { method: 'raman-onset-v1', found: false }, tracks: [{ ...track, onset: undefined }],
      final: { source: 'automatic', found: false, censored: true, outcome: 'censored', censored_at_utc: new Date(T0 * 1000).toISOString(), observed_without_onset_s: 3600 } });
    const inconclusive = result({ auto: { method: 'raman-onset-v1', found: false }, tracks: [{ ...track, onset: undefined }],
      review: { action: 'inconclusive', utc: '2026-12-09T10:00:00Z', actor: 'erfan', note: 'frost on the window' },
      reviews: [{ action: 'inconclusive', utc: '2026-12-09T10:00:00Z', actor: 'erfan', note: 'frost on the window' }],
      final: { source: 'operator', action: 'inconclusive', by: 'erfan', found: false, censored: false, outcome: 'inconclusive',
        inconclusive_reason: 'the reviewer marked the evidence inconclusive' } });
    const calls = stub({ '/review': inconclusive, '/api/onset/runs/r1': censored });
    at('/raman-microscope?run=r1', <OnsetCard />);
    await waitFor(() => expect(screen.getByTestId('onset-status')).toHaveTextContent('No hydrate detected · censored (not reviewed)'));
    expect(screen.getByTestId('onset-induction')).toHaveTextContent('> 1:00:00');
    expect(screen.getByTestId('onset-confirm')).toBeDisabled();
    expect(screen.getByTestId('onset-reject')).toBeDisabled();                        // nothing to reject
    expect(screen.getByTestId('onset-inconclusive')).toBeDisabled();                  // needs a reason
    expect(screen.getByTestId('onset-no-onset')).toBeDisabled();                      // needs the last usable observation
    fireEvent.change(screen.getByTestId('onset-note'), { target: { value: 'frost on the window' } });
    fireEvent.click(screen.getByTestId('onset-inconclusive'));
    await waitFor(() => expect(screen.getByTestId('onset-status')).toHaveTextContent('Inconclusive (erfan)'));
    expect(calls.find((c) => c.url.includes('/review'))?.body).toEqual({ action: 'inconclusive', note: 'frost on the window' });
    expect(screen.getByTestId('onset-time')).toHaveTextContent('inconclusive');
    expect(screen.getByTestId('onset-history')).toHaveTextContent('erfan: inconclusive (“frost on the window”)');
  });

  it('labels pressure-derived values as a planning estimate when reactor pressure is not verified', async () => {
    const planning = result({ conditions: { ...result({}).conditions, measured: false,
        planning_only_reasons: ['pressure is not verified absolute reactor pressure: no reactor pressure was recorded with this run'] },
      final: { ...result({}).final, induction_s: undefined, subcooling_k: undefined,
        planning_estimate: { induction_s: 600, subcooling_k: 3.1, pressure_bar: 26.5, pressure_source: 'declared', why_not_measured: ['x'] } } });
    stub({ '/api/onset/runs/r1': planning });
    at('/raman-microscope?run=r1', <OnsetCard />);
    await waitFor(() => expect(screen.getByTestId('onset-planning-only')).toHaveTextContent('no reactor pressure was recorded'));
    expect(screen.getByTestId('onset-subcooling')).toHaveTextContent('PLANNING ESTIMATE');
    expect(screen.getByTestId('onset-subcooling')).toHaveTextContent('≈ 3.10 K');
    expect(screen.getByTestId('onset-induction')).toHaveTextContent('PLANNING ESTIMATE');
  });

  it('lists LabSpec settings changes and marks them on the plot, with a threshold per settings segment', async () => {
    const segTrack = {
      ...track, onset: undefined,
      indicators: { ...track.indicators, oh_ratio: { ...track.indicators.oh_ratio, status: 'settings changed 1× at this location; no part shows a change past threshold',
        segments: [
          { index: 0, n: 5, from_t: T0, to_t: T0 + 240, status: 'no change past threshold', settings: { hole_um: 150 }, changed: [], baseline_n: 3, baseline_median: 0.6, noise_scale: 0.09 },
          { index: 1, n: 3, from_t: T0 + 300, to_t: T0 + 420, status: 'too few O-H spectra at this location (3; 6 needed)', settings: { hole_um: 500 },
            changed: [{ setting: 'hole_um', from: 150, to: 500 }] },
        ] } },
    };
    stub({ '/api/onset/runs/r1': result({ tracks: [segTrack], auto: { method: 'raman-onset-v1', found: false },
      final: { source: 'automatic', found: false, censored: true, observed_without_onset_s: 600 },
      settings_changes: [{ location: 'LabSpec site A', window: 'oh', t: T0 + 300, utc: new Date((T0 + 300) * 1000).toISOString(), evidence_id: 'raman/s5.csv',
        changes: [{ setting: 'hole_um', from: 150, to: 500 }, { setting: 'nd_filter', from: '3.2%', to: '10%' }], splits_oh: true }] }) });
    at('/raman-microscope?run=r1', <OnsetCard />);
    await waitFor(() => expect(screen.getByTestId('onset-settings-changes')).toHaveTextContent('hole (µm) 150 → 500, ND filter 3.2% → 10%'));
    expect(screen.getByTestId('onset-settings-changes')).toHaveTextContent('analysed separately');
    expect(screen.getAllByTestId('onset-settings-marker')).toHaveLength(1);
    expect(screen.getAllByTestId('onset-threshold')).toHaveLength(1);          // only the segment with a baseline has one
  });

  it('marks the onset row on the depth scan that holds that spectrum', async () => {
    const scan = { scan_id: 's', name: 'scan', format: 'LS6', axis: 'Z', position_unit: 'um', count: 3, complete: true, positions: [0, 10, 20],
      evidence_ids: ['raman/a.csv', 'raman/b.csv', 'raman/c.csv'], acquired_utc: [null, null, null], time_per_point: true, image: null,
      x: [1000, 1001], z: [[1, 2], [3, 4], [5, 6]], z_min: 1, z_max: 6 };
    stub({ '/scans': { scans: [scan] } });
    at('/raman-microscope?run=r1', <DepthScanHeatmap onsetEvidenceId="raman/b.csv" />);
    await waitFor(() => expect(screen.getByTestId('scan-onset-marker')).toHaveAttribute('data-row', '1'));
  });

  it('compares coatings when asked, keeping censored runs as lower bounds', async () => {
    const row = (id: string, coating: string, found: boolean, s: number) => ({ run_id: id, name: id, created_utc: null, coating, capillary: null, cycle: 1, gas: 'CO2',
      pressure_bar: 26.5, pressure_source: 'measured', t_eq_c: 6.2, found, source: 'automatic', confidence: found ? 'corroborated' : null, censored: !found,
      onset_utc: null, induction_s: found ? s : null, induction_bracket_s: null, observed_without_onset_s: found ? null : s, subcooling_k: found ? 3 : null,
      subcooling_vs_pore_k: null, flags: [] });
    const calls = stub({ '/api/onset/compare': { method: 'raman-onset-v1', note: 'Medians use runs with an onset only; censored runs need survival statistics.',
      runs: [row('a', 'SBA-15', true, 600), row('b', 'bare glass', false, 3600), row('c', 'bare glass', true, 1800)],
      by_coating: [{ coating: 'SBA-15', runs: 1, with_onset: 1, censored: 0, median_induction_s: 600 }, { coating: 'bare glass', runs: 2, with_onset: 1, censored: 1, median_induction_s: 1800 }] } });
    at('/experiments', <OnsetComparison />);
    expect(calls).toHaveLength(0);                                   // nothing computed until asked
    fireEvent.click(screen.getByTestId('onset-compare-load'));
    await waitFor(() => expect(screen.getByTestId('onset-strip')).toHaveAttribute('data-points', '3'));
    const rows = screen.getByTestId('onset-compare-groups').querySelectorAll('tbody tr');
    expect(rows[0]).toHaveTextContent('bare glass');               // bare glass first, then SBA-15
    expect(rows[1]).toHaveTextContent('SBA-15');
    expect(screen.getByTestId('onset-strip').querySelectorAll('[data-censored="yes"]')).toHaveLength(1);
  });

  it('picks a registered capillary, or registers one', async () => {
    const cap = { id: 'SBA15-01', coating: 'SBA-15', pore_size_nm: 7.8, inner_diameter_um: 100, runs: 2, last_run: null };
    const calls = stub({ '/api/capillaries': { capillaries: [cap], coatings: [], numbers: [], capillary: { ...cap, id: 'GL-02', coating: 'none', runs: 0 } } });
    const picked: (string | null)[] = [];
    at('/control', <CapillaryPicker value={null} onChange={(v) => picked.push(v)} label="" onLabel={() => {}} />);
    await waitFor(() => expect(calls.some((c) => c.url.includes('/api/capillaries'))).toBe(true));
    fireEvent.click(screen.getByTestId('capillary-add'));
    fireEvent.change(screen.getByLabelText(/^ID/), { target: { value: 'GL-02' } });
    fireEvent.click(screen.getByTestId('capillary-save'));
    await waitFor(() => expect(picked).toContain('GL-02'));
    expect(calls.find((c) => c.body)?.body).toEqual({ id: 'GL-02', coating: 'none' });
  });
});
