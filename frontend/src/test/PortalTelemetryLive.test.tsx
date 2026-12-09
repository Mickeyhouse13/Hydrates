import { describe, it, expect, vi, afterEach } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import { TelemetryTab } from '../components/portal/TelemetryTab';
import { renderWithMantine } from './helpers';

/** A Lab Controller run whose sample count grows by one each read, like a run that is recording. */
function stubGrowingRun(calls: string[]) {
  let n = 3;
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    calls.push(String(url));
    if (String(url).includes('/coverage')) {
      return { ok: true, status: 200, json: async () => ({ run_id: 'r1', source_mode: 'LAB_CONTROLLER', available: true, window: null, started_unix: 0,
        duration_s: 2, n_samples: n, median_interval_s: 1, gap_threshold_s: 3, frame_gaps: [], channels: [] }) } as Response;
    }
    const offset = Number(new URL(String(url), 'http://x').searchParams.get('offset'));
    const all = Array.from({ length: n }, (_, i) => ({ t_s: i, t_run_s: i, channels: { te_control_temp_c: { value: i, quality: 'ok', source: 'TC-36-25' } } }));
    const body = {
      run_id: 'r1', available: true, reason: null, source_mode: 'LAB_CONTROLLER', label: 'Lab Controller', bound_revision: 2,
      pressure_basis: 'unknown', time_basis: { kind: 'elapsed', label: 'Elapsed since run start' }, units: {},
      channel_units: { te_control_temp_c: '°C' }, instruments: {}, samples: all.slice(offset), n_samples: n,
    };
    n += 1;
    return { ok: true, status: 200, json: async () => body } as Response;
  }));
}

describe('Experimental Portal telemetry of a recording run', () => {
  afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers(); });

  it('re-reads the newest samples on its own while the run records', async () => {
    const calls: string[] = [];
    stubGrowingRun(calls);
    renderWithMantine(<TelemetryTab recKey="r1" live />);
    await waitFor(() => expect(screen.getByTestId('telemetry-count')).toHaveTextContent('3 samples'));
    expect(screen.getByTestId('telemetry-live')).toHaveTextContent(/Recording · live/);
    await waitFor(() => expect(screen.getByTestId('telemetry-count')).toHaveTextContent('4 samples'), { timeout: 4000 });
    expect(calls.length).toBeGreaterThanOrEqual(2);
  });

  it('reads once and offers paging for a finished run', async () => {
    const calls: string[] = [];
    stubGrowingRun(calls);
    renderWithMantine(<TelemetryTab recKey="r1" />);
    await waitFor(() => expect(screen.getByTestId('telemetry-count')).toHaveTextContent('3 samples'));
    await new Promise((r) => setTimeout(r, 2500));
    expect(calls.filter((c) => c.includes('/telemetry')).length).toBe(1);      // read once, never polled
    expect(calls.filter((c) => c.includes('/coverage')).length).toBe(1);       // its coverage, also once
    expect(screen.queryByTestId('telemetry-live')).toBeNull();
  });
});
