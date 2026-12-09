/** Peak tracking panel: plots a measured band quantity per spectrum of the selected run, against time or temperature. */
import { describe, it, expect, vi, afterEach } from 'vitest';
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { renderWithMantine } from './helpers';
import { PeakSummary, RamanPeakTracking } from '../components/evidence/RamanPeakTracking';

const band = (position_cm1: number) => ({ position_cm1, snr: 20, found: true });
const row = (i: number, ratio: number, temp: number | null, co2 = false) => ({
  evidence_id: `raman/s${i}.csv`, acquired_utc: null, t_run_s: i * 60, temperature_c: temp, temperature_dt_s: temp === null ? null : 1, scan: null,
  peaks: { oh: { measured: true, bonded_ratio: ratio }, co2: co2 ? { measured: true, found: true, lower: band(1285), upper: band(1388), split_cm1: 103 } : { measured: true, found: false },
    ch4: { measured: false } },
});
const tracking = (rows: unknown[], temperatureAvailable = true) => ({
  run_id: 'r1', rows, snr_found: 5,
  temperature: { label: 'Rail temperature', available: temperatureAvailable, reason: temperatureAvailable ? null : 'This run recorded no samples.', match_window_s: 30 },
});

function stub(body: unknown) {
  const calls: string[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string) => { calls.push(String(url)); return { ok: true, status: 200, json: async () => body } as Response; }));
  return calls;
}
const at = (path: string, el: React.ReactElement) => renderWithMantine(<MemoryRouter initialEntries={[path]}>{el}</MemoryRouter>);

describe('Raman peak tracking', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('asks for a run when none is selected, and fetches nothing', () => {
    const calls = stub({});
    at('/raman-microscope', <RamanPeakTracking />);
    expect(screen.getByTestId('peak-tracking-no-run')).toBeInTheDocument();
    expect(calls).toHaveLength(0);
  });

  it("plots the O-H ratio of the selected run's spectra over time, then against temperature", async () => {
    const calls = stub(tracking([row(0, 0.4, 2), row(1, 0.45, 0), row(2, 1.6, -2, true)]));
    at('/raman-microscope?run=r1', <RamanPeakTracking />);
    await waitFor(() => expect(screen.getByTestId('peak-plot')).toHaveAttribute('data-points', '3'));
    expect(calls[0]).toContain('/api/raman-peaks/runs/r1');
    expect(screen.getByTestId('peak-tracking-count')).toHaveTextContent('3 spectra');
    expect(screen.getByTestId('peak-note')).toHaveTextContent('ratio jumps');
    expect(screen.getByTestId('peak-temperature')).toHaveAttribute('data-points', '3');
    fireEvent.click(within(screen.getByTestId('peak-axis')).getByText('vs temperature'));
    expect(screen.getByTestId('peak-plot')).toHaveAttribute('aria-label', expect.stringContaining('Rail temperature'));
    fireEvent.click(within(screen.getByTestId('peak-metric')).getByText('CO₂ doublet split'));
    expect(screen.getByTestId('peak-plot')).toHaveAttribute('data-points', '1');
  });

  it('plots a scan along its positions', async () => {
    const scan = [0, 1, 2].map((i) => ({ ...row(0, 0.4 + i * 0.5, 1), evidence_id: `raman/z-${i}.csv`, scan: { position: i * 100, index: i + 1, count: 3 } }));
    stub(tracking(scan));
    at('/raman-microscope?run=r1', <RamanPeakTracking />);
    await waitFor(() => expect(screen.getByTestId('peak-plot')).toHaveAttribute('data-points', '3'));
    fireEvent.click(within(screen.getByTestId('peak-axis')).getByText('vs scan position'));
    expect(screen.getByTestId('peak-plot')).toHaveAttribute('aria-label', expect.stringContaining('scan position'));
  });

  it('says so when the run has no temperature to match', async () => {
    stub(tracking([row(0, 0.4, null)], false));
    at('/raman-microscope?run=r1', <RamanPeakTracking />);
    expect(await screen.findByTestId('peak-no-temperature')).toHaveTextContent('This run recorded no samples.');
  });

  it('says so when a run has no spectra', async () => {
    stub(tracking([]));
    at('/raman-microscope?run=r1', <RamanPeakTracking />);
    expect(await screen.findByTestId('peak-tracking-empty')).toBeInTheDocument();
  });

  it('summarises the live spectrum in one line', () => {
    renderWithMantine(<PeakSummary peaks={row(0, 0.412, 1, true).peaks as never} />);
    expect(screen.getByTestId('labspec-peaks')).toHaveTextContent('O–H ratio 0.41 · CO₂ 1285.0 / 1388.0 cm⁻¹ (split 103.0)');
  });
});
