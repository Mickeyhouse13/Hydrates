import { describe, it, expect, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { renderWithMantine } from './helpers';
import { RateSubcoolingChart } from '../components/growth/RateSubcoolingChart';
import { ConditionsCard } from '../components/growth/ConditionsCard';
import { portalApi } from '../utils/portalApi';
import { FrontComparison } from '../components/growth/FrontComparison';
import type { FrontCompareRow, FrontConditions } from '../types/portal';

const row = (over: Partial<FrontCompareRow>): FrontCompareRow => ({
  plotted: true, exclusion_reason: null, source_mode: 'CSV_IMPORT', source_label: 'Imported data (review)', analysis_id: 1, run_id: 'r1', experiment_id: 'e1', created_utc: '', interval: { t_from_s: 0, t_to_s: 12 }, window: null, n_fit_points: 7,
  rate_um_s: 50, rate_sigma_total_um_s: 1, rate_ci95_halfwidth_um_s: 2, rate_sigma_fit_um_s: 0, rate_sigma_calibration_um_s: 1, rate_px_s: 20, um_per_px: 2.5, um_per_px_sigma: 0.05,
  calibration_reference: 'stage micrometer', subcooling_basis: 'fluid_estimate', subcooling_k: 7.5, subcooling_spread_k: 0.2, subcooling_label: 'est', equilibrium_reference: 'm',
  pressure_mean_bar: 60, pressure_basis: 'absolute', rail_temperature_mean_c: 4, flow_water_ul_min: null, flow_methane_sccm: null, telemetry_samples: 13, telemetry_coverage: 1,
  frame_ids: ['a'], frame_links: ['/x'], chart_link: '/thermal?run=r1', analysis_link: '/hydrate', key: 'r1', ...over,
});

describe('RateSubcoolingChart', () => {
  it('draws only plotted physical-rate points, each with both uncertainty bars', () => {
    renderWithMantine(<RateSubcoolingChart rows={[row({}), row({ analysis_id: 2, rate_um_s: 25, subcooling_k: 4.5 }), row({ analysis_id: 3, plotted: false, rate_um_s: null, rate_px_s: 99, exclusion_reason: 'no physical rate' })]} />);
    expect(screen.getAllByTestId('rate-point')).toHaveLength(2);
    expect(screen.getAllByTestId('rate-ybar')).toHaveLength(2);
    expect(screen.getAllByTestId('rate-xbar')).toHaveLength(2);
    expect(screen.getByTestId('rate-chart').getAttribute('data-n')).toBe('2');
  });

  it('marks each point with its data source: filled for imported data, hollow for simulation', () => {
    renderWithMantine(<RateSubcoolingChart rows={[row({}), row({ analysis_id: 2, source_mode: 'SIMULATION', source_label: 'Simulation', subcooling_k: 4.5 })]} />);
    const pts = screen.getAllByTestId('rate-point');
    expect(pts.map((p) => p.getAttribute('data-source'))).toEqual(['CSV_IMPORT', 'SIMULATION']);
    expect(pts[0].querySelector('circle')?.getAttribute('fill')).not.toBe('none');
    expect(pts[1].querySelector('circle')?.getAttribute('fill')).toBe('none');
    expect(pts[1].querySelector('title')?.textContent).toContain('Simulation');
  });

  it('says plainly when nothing can be plotted', () => {
    renderWithMantine(<RateSubcoolingChart rows={[row({ plotted: false, rate_um_s: null, subcooling_k: null })]} />);
    expect(screen.queryAllByTestId('rate-point')).toHaveLength(0);
    expect(screen.getByText(/physical rate and an established subcooling/)).toBeTruthy();
  });
});

describe('ConditionsCard', () => {
  it('shows why conditions are unavailable and offers no chart link for unaligned frames', () => {
    const c: FrontConditions = { available: false, reasons: ['Frame images/a.png is not explicitly aligned to the run\'s time axis.'], window: { available: false, reasons: [] } };
    renderWithMantine(<MemoryRouter><ConditionsCard c={c} /></MemoryRouter>);
    expect(screen.getByTestId('ra-no-chart-link')).toBeTruthy();
    expect(screen.queryByTestId('ra-open-chart')).toBeNull();
    expect(screen.getByTestId('ra-conditions-unavailable').textContent).toContain('not explicitly aligned');
  });

  it('labels the temperature basis and withholds subcooling without an absolute pressure basis', () => {
    const c: FrontConditions = {
      available: true, reasons: [], window: { available: true, reasons: [], basis: 'timestamp', duration_s: 12, chart_link: '/thermal?run=r1&basis=timestamp&from=1&to=13', frame_ids: ['a', 'b'] },
      coverage: { status: 'full', n_samples: 13, window_s: 12, fraction: 1, max_gap_s: 1, start_gap_s: 0, end_gap_s: 0 }, pressure_basis: 'gauge',
      pressure: { n: 13, mean: 60, min: 60, max: 60, sd: 0, unit: 'bar', basis: 'gauge', channel: 'upstream pressure' },
      temperature: { n: 13, mean: 4.06, min: 4, max: 4.12, sd: 0.04, unit: 'degC', label: 'rail temperature: measured by the rail sensor, not in the fluid', kinds: ['imported'] },
      flow: { available: false, reason: 'No flow read-backs were recorded with this run\'s samples.' },
      subcooling: { available: false, reasons: ['Pressure declared gauge. Equilibrium needs absolute pressure.'] },
    };
    renderWithMantine(<MemoryRouter><ConditionsCard c={c} /></MemoryRouter>);
    expect(screen.getByTestId('ra-open-chart').getAttribute('href')).toContain('/thermal?run=r1&basis=timestamp');
    expect(screen.getByTestId('ra-cond-temp').textContent).toContain('not in the fluid');
    expect(screen.getByTestId('ra-cond-pressure').textContent).toContain('basis gauge');
    expect(screen.getByTestId('ra-cond-flow').textContent).toContain('No flow read-backs');
    expect(screen.getByTestId('ra-cond-subcooling').textContent).toContain('Not calculated');
  });
});

describe('comparison export link', () => {
  it('carries the chosen basis and only the flow bounds that are filled in', () => {
    const u = portalApi.frontCompareCsvUrl({ basis: 'rail', source: 'SIMULATION', waterMin: '0.5', waterMax: '', methaneMin: ' ', methaneMax: '2' });
    expect(u).toContain('/api/portal/front-analyses/compare.csv?');
    expect(u).toContain('subcooling_basis=rail');
    expect(u).toContain('source=SIMULATION');
    expect(u).toContain('water_min=0.5');
    expect(u).toContain('methane_max=2');
    expect(u).not.toContain('water_max');
    expect(u).not.toContain('methane_min');
  });
});

describe('FrontComparison defaults', () => {
  it('starts on the measured rail basis, and its export link uses that same basis', async () => {
    const spy = vi.spyOn(portalApi, 'frontCompare').mockResolvedValue({ ok: true, data: { subcooling_basis: 'rail', source_filter: null, rows: [], n_plotted: 0, n_total: 0, note: '' } });
    renderWithMantine(<MemoryRouter><FrontComparison /></MemoryRouter>);
    await waitFor(() => expect(spy).toHaveBeenCalled());
    expect(spy.mock.calls[0][0].basis).toBe('rail');
    expect((screen.getByTestId('fc-basis') as HTMLSelectElement).value).toBe('rail');
    expect(screen.getByTestId('fc-csv').getAttribute('href')).toContain('subcooling_basis=rail');
    expect(screen.getByRole('option', { name: /ESTIMATE, provisional/ })).toBeTruthy();
    spy.mockRestore();
  });
});
