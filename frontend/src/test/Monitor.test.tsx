import { describe, it, expect, vi, afterEach } from 'vitest';
import { screen, waitFor, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { ThermalPressure } from '../pages/ThermalPressure';
import { Overview } from '../pages/Overview';
import { SelectionNote } from '../components/monitor/SelectionNote';
import { renderWithMantine } from './helpers';
import type { SourceData } from '../hooks/useSourceData';

const noSource: SourceData = {
  initialized: true, status: 'no-source', mode: null, revision: null, filename: null, active: null, samples: [], latest: null,
  complete: false, error: null, lastArrivalMs: null, reload: async () => {},
};
const endedRun = {
  run_id: 'abc12345', experiment_id: 'exp1', name: 'Saved', status: 'ended', started_utc: '2026-03-02T10:00:00Z', ended_utc: '2026-03-02T10:10:00Z',
  protocol: null, source: { bound_revision: 4, active_revision: 9, mismatch: true, mode: 'CSV_IMPORT', label: 'Imported data (review session)', pressure_basis: 'unknown' },
};
const samples = (n: number, over: Record<string, unknown> = {}) => Array.from({ length: n }, (_, i) => ({
  t_s: i * 30, t_run_s: null, source_timestamp_utc: new Date((Date.parse('2026-03-02T10:00:00Z') + i * 30000)).toISOString().replace('.000Z', 'Z'),
  rail_temperature_c: null, upstream_pressure_bar: null, kind: 'imported', ...over }));
const telemetry = (pressureBasis: string, rows = samples(5)) => ({
  run_id: 'abc12345', experiment_id: 'exp1', available: true, reason: null, source_mode: 'CSV_IMPORT', label: 'Imported data (review session)', bound_revision: 4,
  pressure_basis: pressureBasis, time_basis: { kind: 'source_timestamp', label: 'Original source timestamps' }, units: { rail_temperature: '°C', upstream_pressure: 'bar' },
  samples: rows, n_samples: rows.length, n_window: rows.length, reduced: false,
});

function stub(handlers: Record<string, () => { status?: number; body: unknown }>, calls: string[] = []) {
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const u = String(url);
    calls.push(`${init?.method ?? 'GET'} ${u}`);
    const key = Object.keys(handlers).find((k) => u.includes(k));
    const h = key ? handlers[key]() : { status: 404, body: { error: 'not stubbed', code: 'x' } };
    return { ok: (h.status ?? 200) < 400, status: h.status ?? 200, json: async () => h.body } as Response;
  }));
  return calls;
}
const saved = (basis: string) => ({
  '/api/lab-runs/abc12345': () => ({ body: { run: endedRun } }),
  '/monitor-samples': () => ({ body: telemetry(basis) }),
  '/api/portal/runs/abc12345': () => ({ body: { record: { annotations: [] } } }),
  '/api/lab-runs/active': () => ({ body: { run: null } }),
  '/api/instruments': () => ({ body: { mode: 'SIMULATION', instruments: [] } }),
});
const thermal = (url: string, src = noSource) => renderWithMantine(<MemoryRouter initialEntries={[url]}><ThermalPressure frames={[]} source={src} run={null} /></MemoryRouter>);

describe('Thermal & Pressure states', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('says so when the requested run does not exist', async () => {
    stub({ '/api/lab-runs/nosuch': () => ({ status: 404, body: { error: 'x', code: 'run_not_found' } }),
      '/monitor-samples': () => ({ status: 404, body: { error: 'No run or experiment record "nosuch"', code: 'record_not_found' } }),
      '/api/portal/runs/nosuch': () => ({ status: 404, body: { error: 'x', code: 'record_not_found' } }) });
    thermal('/thermal?run=nosuch');
    await waitFor(() => expect(screen.getByTestId('monitor-state')).toHaveAttribute('data-state', 'unavailable'));
    expect(screen.getByTestId('monitor-state')).toHaveTextContent(/No run or experiment record/i);
    expect(screen.queryByTestId('cursor-card')).toBeNull();
  });

  it('says so when no source is active and no run is selected', async () => {
    stub({ '/api/lab-runs/active': () => ({ body: { run: null } }) });
    thermal('/thermal');
    await waitFor(() => expect(screen.getByTestId('monitor-state')).toHaveAttribute('data-state', 'no-source'));
  });

  it('opens a saved run from its own record while another source is active, with explicit empty channels', async () => {
    stub(saved('unknown'));
    thermal('/thermal?run=abc12345');
    const info = await screen.findByTestId('thermal-data-info', undefined, { timeout: 4000 });
    await waitFor(() => expect(info).toHaveAttribute('data-count', '5'));
    expect(info).toHaveAttribute('data-review', 'true');
    expect(info).toHaveAttribute('data-revisions', '4');                       // the bound revision, not the active 9
    expect(info).toHaveAttribute('data-basis', 'timestamp');
    expect(screen.getByTestId('monitor-review-note')).toHaveTextContent(/revision 9 is the active source now/);
    expect(await screen.findByTestId('chart-temperature-empty')).toHaveTextContent(/no data for this channel/i);
    expect(screen.getByTestId('chart-pressure-empty')).toBeInTheDocument();
    expect(screen.getByText(/Missing channels: rail temperature, upstream pressure/)).toBeInTheDocument();
    expect(screen.getByTestId('thermal-pressure-basis')).toHaveTextContent(/pressure basis .* unknown/i);
    expect(screen.getByTestId('extra-channels-empty')).toHaveTextContent(/not part of this saved run/i);
    expect(screen.getByTestId('gap-list')).toHaveTextContent(/No gaps/);
  });

  it('keeps the observed, received and plan times apart at the cursor', async () => {
    stub(saved('absolute'));
    thermal('/thermal?run=abc12345&basis=timestamp&at=1772445630');
    const ro = await screen.findByTestId('cursor-readout', undefined, { timeout: 4000 });
    expect(screen.getByTestId('cursor-observed')).toHaveTextContent('2026-03-02T10:00:30Z');
    expect(ro).toHaveTextContent(/Received by the app/);
    expect(ro).toHaveTextContent(/not applicable \(imported file\)/);
    expect(ro).toHaveTextContent(/Plan time/);
    expect(screen.queryByTestId('thermal-pressure-basis')).toBeNull();
  });
});

describe('Overview with no live source', () => {
  afterEach(() => vi.unstubAllGlobals());
  it('shows the state message and keeps stream, freshness and availability as separate badges', async () => {
    stub({ '/api/lab-runs/active': () => ({ body: { run: null } }), '/api/instruments': () => ({ body: { mode: 'SIMULATION', instruments: [] } }) });
    renderWithMantine(<MemoryRouter><Overview frames={[]} mode="SIMULATION" run={null} source={noSource} transport="disconnected" /></MemoryRouter>);
    await waitFor(() => expect(screen.getByTestId('monitor-state')).toHaveAttribute('data-state', 'no-source'));
    expect(screen.getByTestId('status-transport')).toHaveTextContent(/disconnected/i);
    expect(screen.getByTestId('status-freshness')).toHaveTextContent(/no-source/i);
    expect(screen.getByTestId('status-run-id')).toHaveTextContent('none selected');
    expect(screen.getByTestId('alerts-none')).toBeInTheDocument();
  });

  it('with the Lab Controller receiving, explains the empty T/P charts and shows its own readings live', async () => {
    const ok = (value: number) => ({ value, quality: 'ok', collected_unix_s: 1000 });
    const history = { now: 1000, run: null, points: [{ t: 999, v: { te_control_temp_c: 4.25 } }, { t: 1000, v: { te_control_temp_c: 4.5 } }],
      latest: { te_control_temp_c: ok(4.5), te_setpoint_c: ok(4), pump_rate_h2o_ul_min: ok(12.5), bronkhorst_water_mass_flow: ok(0.731) }, last_valid: {} };
    const calls = stub({ '/api/lab-runs/active': () => ({ body: { run: null } }), '/api/instruments': () => ({ body: { mode: 'LIVE', instruments: [] } }),
      '/api/lab/history': () => ({ body: history }),
      '/api/lab/instruments': () => ({ body: { instruments: { temperature: { connected: true }, pump: { connected: true, simulated: true }, flow: { connected: false } } } }) });
    const lab: SourceData = {
      ...noSource, status: 'receiving', mode: 'LAB_CONTROLLER', revision: 1, lastArrivalMs: Date.now(),
      active: { revision: 1, created_utc: '', activated_utc: '', mode: 'LAB_CONTROLLER', n_samples: 0,
        config: { mode: 'LAB_CONTROLLER', source: { filename: null }, pressure_basis: 'unknown', calibration: {} } } as unknown as SourceData['active'],
    };
    renderWithMantine(<MemoryRouter><Overview frames={[]} mode="LIVE" run={null} source={lab} transport="connected" /></MemoryRouter>);
    await waitFor(() => expect(screen.getByTestId('monitor-state')).toHaveAttribute('data-state', 'no-eligible'));
    expect(screen.getByTestId('monitor-state')).toHaveTextContent(/Lab Controller supplies no rail temperature or upstream pressure/);
    expect(screen.getByTestId('monitor-state')).not.toHaveTextContent(/No samples have arrived/);
    expect(screen.getByTestId('status-latest')).toHaveTextContent('No rail temperature or pressure from this source');
    const cold = await screen.findByTestId('lab-ov-cold');
    await waitFor(() => expect(cold).toHaveTextContent('4.50'));
    expect(cold).toHaveTextContent('Copper cold-block temperature (TE MP-2444)');
    expect(cold).not.toHaveTextContent(/rail/i);
    expect(screen.getByTestId('lab-ov-rate')).toHaveTextContent('12.5');
    expect(screen.getByTestId('lab-ov-flow')).toHaveTextContent('0.731');
    expect(screen.getByTestId('lab-overview-connected')).toHaveTextContent('2 of 3 instruments connected (1 simulated)');
    expect(calls.some((c) => c.includes('/api/lab/history?seconds=300'))).toBe(true);
  });

  it('shows no Lab Controller card for another source', async () => {
    stub({ '/api/lab-runs/active': () => ({ body: { run: null } }), '/api/instruments': () => ({ body: { mode: 'SIMULATION', instruments: [] } }) });
    renderWithMantine(<MemoryRouter><Overview frames={[]} mode="SIMULATION" run={null} source={noSource} transport="connected" /></MemoryRouter>);
    await waitFor(() => expect(screen.getByTestId('monitor-state')).toBeInTheDocument());
    expect(screen.queryByTestId('lab-overview')).toBeNull();
  });
});

describe('Operator note on a selection', () => {
  afterEach(() => vi.unstubAllGlobals());
  const props = { runKey: 'abc12345', run: null, chart: 'thermal' as const, basis: 'elapsed' as const, annotations: [], onSaved: () => {}, onOpen: () => {} };
  const ui = (selection: { from: number; to: number } | null, onSaved = () => {}) => renderWithMantine(<MemoryRouter><SelectionNote {...props} selection={selection} onSaved={onSaved} /></MemoryRouter>);

  it('cannot be saved without a selection and text', () => {
    ui(null);
    expect(screen.getByTestId('selection-summary')).toHaveTextContent(/Click a chart to select a point/);
    expect(screen.getByTestId('selection-note-save')).toBeDisabled();
  });

  it('retries with the same request id, and uses a new one after a success', async () => {
    const bodies: { request_id: string; x_from: number; x_to: number; chart: string; time_basis: string; text: string }[] = [];
    let n = 0;
    vi.stubGlobal('fetch', vi.fn(async (_u: string, init?: RequestInit) => {
      bodies.push(JSON.parse(String(init?.body)));
      n += 1;
      if (n === 1) return { ok: false, status: 503, json: async () => ({ error: 'Temporarily unavailable', code: 'busy' }) } as Response;
      return { ok: true, status: 200, json: async () => ({ annotation: { id: 1 }, duplicate: false, record: {} }) } as Response;
    }));
    const saved = vi.fn();
    ui({ from: 12.5, to: 40 }, saved);
    expect(screen.getByTestId('selection-summary')).toHaveTextContent(/Interval 12\.5 s → 40\.0 s \(27\.5 s\)/);
    fireEvent.change(screen.getByTestId('selection-note-text'), { target: { value: 'dip' } });
    fireEvent.click(screen.getByTestId('selection-note-save'));
    expect(await screen.findByTestId('selection-note-msg')).toHaveTextContent(/Temporarily unavailable/);
    expect(saved).not.toHaveBeenCalled();
    fireEvent.click(screen.getByTestId('selection-note-save'));
    await waitFor(() => expect(saved).toHaveBeenCalledTimes(1));
    expect(bodies).toHaveLength(2);
    expect(bodies[0].request_id).toBe(bodies[1].request_id);                  // a retried write cannot be duplicated
    expect(bodies[1]).toMatchObject({ x_from: 12.5, x_to: 40, chart: 'thermal', time_basis: 'elapsed', text: 'dip' });
    fireEvent.change(screen.getByTestId('selection-note-text'), { target: { value: 'next' } });
    fireEvent.click(screen.getByTestId('selection-note-save'));
    await waitFor(() => expect(bodies).toHaveLength(3));
    expect(bodies[2].request_id).not.toBe(bodies[1].request_id);
  });
});
