/** Run Control: channel-by-channel readiness before recording, and which missing channels matter for the protocol. */
import { describe, it, expect, vi, afterEach } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import { renderWithMantine } from './helpers';
import { ChannelReadiness } from '../components/run/ChannelReadiness';
import { readiness } from '../components/run/readinessModel';
import type { Instruments, LabHistory } from '../components/lab/data';

const NOW = 5000;
const ok = (value: number) => ({ value, quality: 'ok', collected_unix_s: NOW - 1 });
const history = (latest: LabHistory['latest']): LabHistory => ({ now: NOW, run: null, points: [], latest, last_valid: {} });
const all = { te_control_temp_c: ok(5), te_setpoint_c: ok(4), pump_rate_h2o_ul_min: ok(10), bronkhorst_water_mass_flow: ok(0.6) };
const conn = (simulated = false) => ({ connected: true, simulated });
const instruments = (over: Partial<Instruments> = {}): Instruments => ({ temperature: conn(), pump: conn(), flow: conn(), purge: undefined, ...over });

describe('channel readiness model', () => {
  it('keeps connected, valid and ready apart', () => {
    // pump connected but its reading is stale; meter not connected
    const h = history({ ...all, pump_rate_h2o_ul_min: { value: 10, quality: 'stale', collected_unix_s: NOW - 90 } });
    const r = readiness('B', h, instruments({ flow: { connected: false } }), 'LAB_CONTROLLER');
    const row = (label: string) => r.rows.find((x) => x.def.label === label)!;
    expect(row('Cold-block temperature')).toMatchObject({ connected: true, valid: true, ready: true, blocking: false });
    expect(row('Harvard water rate')).toMatchObject({ connected: true, valid: false, ready: false, blocking: true });
    expect(row('Bronkhorst mass flow')).toMatchObject({ connected: false, valid: false, ready: false, blocking: true, note: 'Instrument not connected' });
    expect(r.ready).toBe(false);
    expect(r.missingRequired).toEqual(['Harvard water rate', 'Bronkhorst mass flow']);
  });

  it('the same missing flow meter blocks protocol B, is only "used" by D, and does not matter for C', () => {
    const h = history(all), inst = instruments({ flow: { connected: false } });
    expect(readiness('B', h, inst, 'LAB_CONTROLLER')).toMatchObject({ ready: false, missingRequired: ['Bronkhorst mass flow'] });
    const d = readiness('D', h, inst, 'LAB_CONTROLLER');
    expect(d.ready).toBe(true);
    expect(d.missingUsed).toContain('Bronkhorst mass flow');
    const c = readiness('C', h, inst, 'LAB_CONTROLLER');
    expect(c.ready).toBe(true);
    expect(c.missingUsed).not.toContain('Bronkhorst mass flow');
    expect(c.missingUsed).toContain('Reactor pressure');                  // every protocol has pressure targets; no channel yet
  });

  it('valid readings are not ready to record when the active saved source is not Lab Controller', () => {
    const r = readiness('C', history(all), instruments(), 'SIMULATION');
    expect(r.rows[0]).toMatchObject({ valid: true, ready: false, note: 'Active saved source is not Lab Controller, so it would not be recorded' });
    expect(r.ready).toBe(false);
  });
});

describe('channel readiness card', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('shows each channel and names what is missing for the selected protocol', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      const u = String(url);
      const body = u.includes('/api/lab/history') ? history({ ...all, pump_rate_h2o_ul_min: { value: null, quality: 'missing', collected_unix_s: null } })
        : { instruments: instruments({ temperature: conn(true) }) };
      return { ok: true, status: 200, json: async () => body } as Response;
    }));
    renderWithMantine(<ChannelReadiness templateId="B" sourceMode="LAB_CONTROLLER" />);
    await waitFor(() => expect(screen.getByTestId('channel-readiness-verdict')).toHaveTextContent('Not ready to record'));
    expect(screen.getByTestId('channel-readiness-missing')).toHaveTextContent('Missing for protocol B: Harvard water rate.');
    expect(screen.getByTestId('ready-pump_rate_h2o_ul_min')).toHaveAttribute('data-blocking', 'true');
    expect(screen.getByTestId('ready-te_control_temp_c')).toHaveAttribute('data-ready', 'true');
    expect(screen.getByTestId('ready-te_control_temp_c')).toHaveTextContent('(SIM)');
    expect(screen.getByTestId('channel-readiness-simulated')).toBeInTheDocument();
    expect(screen.getByTestId('ready-pressure')).toHaveAttribute('data-need', 'used');
    expect(screen.getByLabelText('Ready to record: no', { selector: 'svg' })).toBeTruthy();
  });
});
