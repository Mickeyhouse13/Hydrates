/** A saved run shows the source and instruments that recorded it, never the ones connected now. */
import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest';
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { renderWithMantine } from './helpers';
import { LabThermal } from '../components/lab/LabThermal';

const NOW = 2000;
const ok = (value: number) => ({ value, quality: 'ok', collected_unix_s: NOW - 1 });
const latest = { te_control_temp_c: ok(4.2), te_setpoint_c: ok(4), te_output_on: ok(1), te_output_power_pct: ok(30) };
const points = [{ t: NOW - 2, v: { te_control_temp_c: 4.1 } }, { t: NOW - 1, v: { te_control_temp_c: 4.2 } }];
// the live controller now runs simulated instruments
const live = { temperature: { connected: true, identity: 'TE Technology TC-36-25', port: 'SIM', simulated: true, details: { Alarms: 'open sensor 2' } } };
const hardware = { run_id: 'hw1', source_mode: 'LAB_CONTROLLER', source_label: 'Lab Controller', captured_utc: '2026-12-01T09:00:00.000+00:00',
  instruments: { temperature: { identity: 'TE Technology TC-36-25', port: 'COM5', details: { 'Control type': 'PID', Alarms: 'none' } } } };
const older = { run_id: 'old1', source_mode: 'LAB_CONTROLLER', source_label: 'Lab Controller', captured_utc: '2026-11-01T09:00:00.000+00:00', instruments: null };

function stub(recorded: object) {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const u = String(url);
    const run = new URL(u, 'http://x').searchParams.get('run');
    const body = u.includes('/api/lab/history') ? { now: NOW, run, points, latest, last_valid: {}, ...(run ? { recorded } : {}) }
      : u.includes('/api/lab/instruments') ? { instruments: live } : null;
    return { ok: body !== null, status: body ? 200 : 404, json: async () => body ?? { error: 'x', code: 'x' } } as Response;
  }));
}
const open = (path: string) => renderWithMantine(<MemoryRouter initialEntries={[path]}><LabThermal run={null} /></MemoryRouter>);

describe('Thermal & Pressure saved run', () => {
  beforeEach(() => sessionStorage.clear());
  afterEach(() => vi.unstubAllGlobals());

  it('shows the hardware that recorded the run while live is SIM, and the current port again after switching to Live', async () => {
    stub(hardware);
    open('/thermal?run=hw1');
    await waitFor(() => expect(screen.getByTestId('lab-recorded-by')).toHaveTextContent('Recorded by Lab Controller: TE Technology TC-36-25 · COM5'));
    expect(screen.getByTestId('lab-control-temp')).toHaveTextContent('TC-36-25 · COM5');
    expect(screen.getByTestId('lab-control-temp')).not.toHaveTextContent('SIM');
    expect(screen.getByTestId('device-identity')).toHaveTextContent('TE Technology TC-36-25 · COM5');
    expect(screen.getByTestId('device-recorded')).toBeInTheDocument();
    expect(screen.queryByTestId('lab-alarm')).toBeNull();                      // today's alarm is not this run's
    fireEvent.click(within(screen.getByTestId('lab-view')).getByText('Live'));
    await waitFor(() => expect(screen.getByTestId('lab-control-temp')).toHaveTextContent('TC-36-25 · SIM'));
    expect(screen.queryByTestId('lab-recorded-by')).toBeNull();
    expect(screen.queryByTestId('device-recorded')).toBeNull();
    expect(screen.getByTestId('device-identity')).toHaveTextContent('TE Technology TC-36-25 · SIM');
    expect(screen.getByTestId('lab-alarm')).toBeInTheDocument();
  });

  it('an older run without saved instruments hides the port instead of borrowing the live one', async () => {
    stub(older);
    open('/thermal?run=old1');
    await waitFor(() => expect(screen.getByTestId('lab-recorded-by')).toHaveTextContent('predates instrument capture'));
    expect(screen.getByTestId('lab-control-temp')).toHaveTextContent('TC-36-25');
    expect(screen.getByTestId('lab-control-temp')).not.toHaveTextContent('SIM');
    expect(screen.getByTestId('device-identity')).toHaveTextContent('Instrument not recorded with this run');
  });
});
