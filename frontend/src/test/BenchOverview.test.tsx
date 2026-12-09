/** The bench Overview for the Lab Controller: each state the bench can be in renders as itself. */
import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { Overview } from '../pages/Overview';
import { renderWithMantine } from './helpers';
import type { SourceData } from '../hooks/useSourceData';
import type { LabRun } from '../types/runControl';
import { gapSpans, timeBreaks } from '../components/lab/chartMath';
import { compact, fixed } from '../components/overview/overviewModel';

const lab: SourceData = {
  initialized: true, status: 'receiving', mode: 'LAB_CONTROLLER', revision: 1, filename: null, samples: [], latest: null,
  complete: false, error: null, lastArrivalMs: Date.now(), reload: async () => {},
  active: { revision: 1, created_utc: '', activated_utc: '', mode: 'LAB_CONTROLLER', n_samples: 0,
    config: { mode: 'LAB_CONTROLLER', source: { filename: null }, pressure_basis: 'unknown', calibration: {} } } as unknown as SourceData['active'],
};
const NOW = 2000;
const ok = (value: number, at = NOW - 1) => ({ value, quality: 'ok', collected_unix_s: at });
const history = (latest: Record<string, unknown>, extra: Record<string, unknown> = {}) => ({
  now: NOW, run: null, last_valid: {}, latest,
  points: [{ t: NOW - 2, v: { te_control_temp_c: 7.98, te_setpoint_c: -7 } }, { t: NOW - 1, v: { te_control_temp_c: 7.99, te_setpoint_c: -7 } }], ...extra,
});
const all = { te_control_temp_c: ok(7.99), te_setpoint_c: ok(-7), te_output_on: ok(0), pump_rate_h2o_ul_min: ok(0), pump_state_code: ok(0),
  bronkhorst_water_mass_flow: ok(-0.064), te_alarm_count: ok(0) };
const connected = { temperature: { connected: true, port: 'COM3', details: { Alarms: 'none' } }, pump: { connected: true }, flow: { connected: true } };

const STARTED = '2026-12-09T10:00:00Z';
const at = (s: number) => new Date(Date.parse(STARTED) + s * 1000).toISOString();
function makeRun(over: Partial<LabRun> = {}): LabRun {
  return {
    run_id: 'DEMO-01', experiment_id: 'e1', name: 'Demo', status: 'running', created_utc: STARTED, started_utc: STARTED, ended_utc: null, elapsed_s: 758,
    protocol: { current_index: 0, steps: [{ title: 'Baseline' }, { title: 'Cool' }, { title: 'Hold' }] as never, progress: { completed: 0, total: 3 } },
    current_index: 0, source: { mode: 'LAB_CONTROLLER', label: 'Lab Controller' } as LabRun['source'],
    recording: { active: true, fault: null, foreign_samples_skipped: 0 },
    events: [
      { id: 1, run_id: 'DEMO-01', ts_utc: at(0), kind: 'started', step_index: null, detail: {} },
      { id: 2, run_id: 'DEMO-01', ts_utc: at(190), kind: 'step_changed', step_index: 0, detail: {} },
      { id: 3, run_id: 'DEMO-01', ts_utc: at(741), kind: 'alarm', step_index: null, detail: { count: 1, alarms: 'open sensor 2' } },
    ],
    ...over,
  } as LabRun;
}

function stub(h: object, instruments: object = connected, extra: Record<string, unknown> = {}, calls: string[] = []) {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const u = String(url);
    calls.push(u);
    const body = u.includes('/api/lab/history') ? h : u.includes('/api/lab/instruments') ? { instruments }
      : u.includes('/api/labspec/status') ? { state: 'watching', scan_error: null, saving_to: null }
        : Object.entries(extra).find(([k]) => u.includes(k))?.[1] ?? null;
    return { ok: body !== null, status: body !== null ? 200 : 404, json: async () => body ?? { error: 'not stubbed', code: 'x' } } as Response;
  }));
  return calls;
}
const show = (run: LabRun | null) => renderWithMantine(<MemoryRouter><Overview frames={[]} mode="LIVE" run={run} source={lab} transport="connected" /></MemoryRouter>);
const card = async (id: string) => { const c = await screen.findByTestId(id); await waitFor(() => expect(c).toHaveAttribute('data-quality', expect.stringMatching(/./))); return c; };

describe('Bench Overview (Lab Controller)', () => {
  beforeEach(() => sessionStorage.clear());
  afterEach(() => vi.unstubAllGlobals());

  it('with no run selected, keeps live readings, says nothing is recorded and links to Run Control', async () => {
    stub(history(all));
    show(null);
    const strip = screen.getByTestId('run-status-panel');
    expect(within(strip).getByTestId('status-run-id')).toHaveTextContent('none selected');
    expect(within(strip).getByTestId('ov-recording')).toHaveTextContent('Not recording');
    expect(within(strip).getByTestId('ov-no-run')).toHaveTextContent(/not being recorded/);
    expect(within(strip).getByTestId('ov-open-run')).toHaveAttribute('href', '/protocols');
    expect(within(strip).getByTestId('ov-view')).toHaveTextContent('Live');
    expect(within(strip).getByTestId('status-transport')).toBeInTheDocument();
    expect(within(strip).getByTestId('status-freshness')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByTestId('ov-card-temp-value')).toHaveTextContent('7.99'));
    expect(screen.getByTestId('ov-events')).toHaveTextContent('No run selected');
    expect(screen.getByTestId('ov-raman-count')).toHaveTextContent('—');
  });

  it('for a recording run shows its state, elapsed time, step, source and persisted events, linking to the open run', async () => {
    stub(history(all), connected, { '/api/portal/runs/DEMO-01/evidence': { evidence: [] } });
    show(makeRun());
    const strip = screen.getByTestId('run-status-panel');
    expect(within(strip).getByTestId('status-run-id')).toHaveTextContent('DEMO-01');
    expect(within(strip).getByTestId('ov-recording')).toHaveTextContent('Recording');
    expect(within(strip).getByTestId('ov-elapsed')).toHaveTextContent(/00:12:3\d/);
    expect(within(strip).getByTestId('status-step')).toHaveTextContent('1/3 Baseline');
    expect(within(strip).getByTestId('ov-source')).toHaveTextContent('Lab Controller');
    expect(within(strip).getByTestId('ov-open-run')).toHaveAttribute('href', '/experiments/DEMO-01');
    const events = screen.getAllByTestId('ov-event');
    expect(events.map((e) => e.getAttribute('data-kind'))).toEqual(['alarm', 'step_changed', 'started']);
    expect(events[0]).toHaveTextContent('00:12:21');
    expect(events[0]).toHaveTextContent('TE alarm reported · open sensor 2');
    expect(events[1]).toHaveTextContent('Protocol step changed · Baseline');
    expect(events[2]).toHaveTextContent('Recording started · Lab Controller source');
    await waitFor(() => expect(screen.getByTestId('ov-evidence-latest')).toHaveTextContent('No files attached to this run yet.'));
    expect(screen.getByTestId('ov-watcher')).toHaveTextContent('Watcher: watching');
    expect(screen.getByTestId('ov-manual-import')).toHaveAttribute('href', '/raman-microscope?section=raman&run=DEMO-01');
  });

  it('reopening a finished run reads its recorded history, labels it Saved run and links the latest evidence item', async () => {
    sessionStorage.setItem('mh100.labView', 'saved');
    const calls = stub(history(all, { run: 'DEMO-01' }), connected, { '/api/portal/runs/DEMO-01/evidence': { evidence: [
      { id: 'raman/a.csv', kind: 'raman', file: 'raman/a.csv', original_filename: 'a.txt', acquired_utc: '2026-12-09T10:05:00Z', captured_utc: null, imported_utc: null },
      { id: 'images/b.png', kind: 'image', file: 'images/b.png', original_filename: null, acquired_utc: null, captured_utc: '2026-12-09T10:07:00Z', imported_utc: null },
    ] } });
    show(makeRun({ status: 'ended', ended_utc: at(900), elapsed_s: 900, recording: { active: false, fault: null, foreign_samples_skipped: 0 } }));
    await waitFor(() => expect(calls.some((c) => c.includes('/api/lab/history?run=DEMO-01'))).toBe(true));
    expect(calls.some((c) => c.includes('/api/lab/history?seconds='))).toBe(false);
    const strip = screen.getByTestId('run-status-panel');
    expect(strip).toHaveAttribute('data-view', 'saved');
    expect(within(strip).getByTestId('ov-view')).toHaveTextContent('Saved run DEMO-01');
    expect(within(strip).getByTestId('ov-recording')).toHaveTextContent('Finished');
    expect(within(strip).getByTestId('status-availability')).toBeInTheDocument();
    expect(await card('ov-card-temp')).toHaveAttribute('data-quality', 'recorded');
    expect(screen.getByTestId('ov-card-temp-sample')).toHaveTextContent(/^Recorded /);
    expect(screen.getByTestId('ov-trend-window')).toHaveTextContent('whole run');
    expect(screen.getByTestId('ov-chart-temperature')).toHaveTextContent('+1 s');            // run time, not "Now"
    expect(screen.getByTestId('ov-chart-temperature')).not.toHaveTextContent('Now');
    expect(screen.queryByTestId('ov-sources')).toBeNull();                                  // no live facts in a saved run
    expect(await screen.findByTestId('ov-raman-count')).toHaveTextContent('1');
    expect(screen.getByTestId('ov-image-count')).toHaveTextContent('1');
    expect(await screen.findByTestId('ov-evidence-latest-link')).toHaveAttribute('href', '/raman-microscope?section=microscope&run=DEMO-01&item=images%2Fb.png');
  });

  it('prints a genuine Harvard zero as 0 µL/min (fresh) and a negative Bronkhorst flow signed', async () => {
    stub(history(all));
    show(null);
    const pump = await card('ov-card-pump');
    await waitFor(() => expect(screen.getByTestId('ov-card-pump-value')).toHaveTextContent('0 µL/min'));
    expect(pump).toHaveAttribute('data-quality', 'fresh');
    expect(pump).toHaveTextContent('Pump-reported · Idle');
    expect(screen.getByTestId('ov-card-pump-sample')).toHaveTextContent('1 s ago');
    const flow = screen.getByTestId('ov-card-flow');
    expect(screen.getByTestId('ov-card-flow-value')).toHaveTextContent('−0.064 g/h');
    expect(flow).toHaveAttribute('data-quality', 'fresh');
    expect(flow).toHaveTextContent('Measured · Signed flow · below zero');
    expect(screen.getByTestId('ov-card-temp')).toHaveTextContent('Setpoint −7.00 °C · Output off');
  });

  it('marks stale telemetry: last valid value kept, dimmed, with its time and an attention item', async () => {
    stub(history({ ...all, te_control_temp_c: { value: 9.1, quality: 'stale', collected_unix_s: NOW - 1 } },
      { last_valid: { te_control_temp_c: { value: 7.5, collected_unix_s: NOW - 60 } } }));
    show(null);
    const temp = await card('ov-card-temp');
    await waitFor(() => expect(temp).toHaveAttribute('data-quality', 'stale'));
    expect(screen.getByTestId('ov-card-temp-value')).toHaveTextContent('7.50');           // the last valid value, not the stale 9.1
    expect(screen.getByTestId('ov-card-temp-quality')).toHaveTextContent('Stale');
    expect(screen.getByTestId('ov-card-temp-sample')).toHaveTextContent(/Stale · last valid/);
    expect(screen.getByTestId('attention-stale-te_control_temp_c')).toHaveTextContent('Cold-block temperature is stale');
  });

  it('lists the Sensor 2 TE alarm and unavailable reactor pressure, each linking to its page', async () => {
    stub(history({ ...all, te_alarm_count: ok(1) }), { ...connected, temperature: { connected: true, details: { Alarms: 'open sensor 2' } } });
    show(null);
    const alarm = await screen.findByTestId('attention-te-alarm');
    expect(alarm).toHaveTextContent('Open sensor 2: TE controller alarm');
    expect(alarm).toHaveTextContent('Sensor 2 flagged invalid');
    expect(within(alarm).getByRole('link')).toHaveAttribute('href', '/thermal');
    const p = screen.getByTestId('attention-pressure');
    expect(p).toHaveTextContent('Reactor pressure unavailable');
    expect(within(p).getByRole('link')).toHaveAttribute('href', '/status');
    const pc = screen.getByTestId('ov-card-pressure');
    expect(pc).toHaveAttribute('data-quality', 'unavailable');
    expect(screen.getByTestId('ov-card-pressure-value')).toHaveTextContent('—');
    expect(pc).toHaveTextContent('No verified pressure source');
    expect(pc).toHaveTextContent('No valid sample');
    expect(screen.getByTestId('ov-sources')).toHaveTextContent('Sources TE · Harvard · Bronkhorst');
  });

  it('shades a real sample gap in the trend instead of drawing across it', async () => {
    stub(history(all, { points: [
      { t: NOW - 60, v: { te_control_temp_c: 8, te_setpoint_c: -7 } }, { t: NOW - 59, v: { te_control_temp_c: 8, te_setpoint_c: -7 } },
      { t: NOW - 58, v: { te_control_temp_c: 8, te_setpoint_c: -7 } }, { t: NOW - 10, v: { te_control_temp_c: 8.1, te_setpoint_c: -7 } },
      { t: NOW - 9, v: { te_control_temp_c: 8.1, te_setpoint_c: -7 } }] }));
    show(null);
    await waitFor(() => expect(screen.getAllByTestId('ov-chart-temperature-gap')).toHaveLength(1));
  });
});

describe('overview model and chart gaps', () => {
  it('formats zero and signed values as numbers', () => {
    expect(compact(0)).toBe('0');
    expect(compact(-0.0641)).toBe('−0.064');
    expect(fixed(-7, 2)).toBe('−7.00');
  });
  it('finds both missing readings and missing samples', () => {
    const t = [0, 1, 2, 3, 20, 21];
    expect([...timeBreaks(t)]).toEqual([4]);
    expect(gapSpans(t, [1, null, 1, 1, 1, 1])).toEqual([[0, 2], [3, 20]]);
  });
});
