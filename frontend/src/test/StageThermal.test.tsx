import { describe, it, expect, vi, afterEach } from 'vitest';
import { fireEvent, screen, waitFor } from '@testing-library/react';
import { StageThermalTab } from '../components/portal/StageThermalTab';
import { renderWithMantine } from './helpers';

const ID = {
  run_id: 'r1', source_mode: 'LAB_CONTROLLER', available: true, simulated: false,
  channels: { temperature: 'te_control_temp_c', setpoint: 'te_setpoint_c', drive: 'te_output_power_pct', drive_unit: '%' },
  sensor_note: 'Copper cold-block temperature (MP-2444 thermistor): the stage, not the fluid.', noise_k: 0.005, n_samples: 3600,
  steps: [{ setpoint_c: 5, start_c: 20, step_k: -15, duration_s: 900, at_s: 0, dead_time_s: 2.5, t63_s: 25, rise_10_90_s: 30, overshoot_pct: 7.3,
    settling_band_k: 0.1, settling_s: 251.5, steady_error_k: 0.001, steady_drive: 0.87, settled: true }],
  plant: { usable: true, tau_s: 120.4, gain_k_per_unit: -17.276, t_free_c: 19.95, delay_s: 2.5, r2: 0.99, n_points: 4784 },
  heat_leak: { usable: true, n_setpoints: 3, drive_per_k: -0.0578, zero_drive_c: 19.99 },
  design_comparison: { available: false, note: 'No designed time constant.' },
};
const HEAT_EVENT = {
  run_id: 'r1', available: true, probe_channel: 'capillary_wall_c', simulated: false, n_holds: 1, n_analysed: 1, n_events: 1, detection_limit_k: 0.0137,
  first_event: { onset_s: 698, after_hold_start_s: 523, alarm_s: 703, peak_k: 0.0721, peak_s: 734, snr: 15.8, end_s: 1053, ended: true, area_k_s: 11.345 },
  onset_s: 698, series: [[0, 0.3], [700, 0.3], [734, 0.37], [1100, 0.3]], method: 'CUSUM.', heat_note: 'K·s until calibrated.', holds: [],
};
const NO_PROBE = { run_id: 'r1', available: false, probe_channel: 'capillary_wall_c', reason: "No capillary-wall probe readings in this run. Fit a thermistor on the TE controller's input 2." };
const COMBINED = { n_runs: 4, n_with_data: 3, n_steps: 7, include_simulated: false, heat_leak: null,
  combined: { plant_tau_s: 118, plant_gain: -17, t_free_c: 20, delay_s: 2, n_plant_fits: 3, t63_s: 26, settling_s: 240, overshoot_pct: 8 } };

function stub(heat: object, urls: string[] = []) {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const u = String(url); urls.push(u);
    const body = u.includes('/heat-release') ? heat : u.includes('/runs/') ? ID : COMBINED;
    return { ok: true, status: 200, statusText: '', json: async () => body, text: async () => JSON.stringify(body) } as Response;
  }));
  return urls;
}
afterEach(() => vi.unstubAllGlobals());

describe('Stage thermal tab', () => {
  it('shows the heat-release onset, the plant model, steps, heat leak and the combined figures', async () => {
    const urls = stub(HEAT_EVENT);
    renderWithMantine(<StageThermalTab recKey="r1" />);
    const ev = await screen.findByTestId('heat-event');
    expect(ev.textContent).toContain('698.0 s');
    expect(ev.textContent).toContain('523 s into the hold');
    expect(ev.textContent).toContain('0.072 K');
    expect(await screen.findByTestId('heat-chart')).toBeTruthy();
    const id = await screen.findByTestId('thermal-id');
    expect(id.textContent).toContain('120 s');                  // tau
    expect(id.textContent).toContain('-17.276 K');              // gain per % of drive
    expect(id.textContent).toContain('252 s');                  // settling of the step (251.5 s, rounded)
    expect(screen.getByTestId('heat-leak').textContent).toContain('0.058 % of drive per kelvin below 20.0 °C');
    await waitFor(() => expect(screen.getByTestId('thermal-combined').textContent).toContain('3 of 4 runs'));
    fireEvent.click(screen.getByLabelText('Include simulated runs'));
    await waitFor(() => expect(urls.some((u) => u.includes('include_simulated=true'))).toBe(true));
  });

  it('says what is missing when no probe was fitted', async () => {
    stub(NO_PROBE);
    renderWithMantine(<StageThermalTab recKey="r1" />);
    expect((await screen.findByTestId('heat-reason')).textContent).toContain('input 2');
  });
});
