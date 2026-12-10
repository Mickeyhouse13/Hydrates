/** Stage Humidity: margin with the probe that sets it, valve command beside measured flow, "dry" withheld on a fault or a
 * stale probe, other circuits explicitly unavailable, and the Overview's stage tile and attention items. */
import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { renderWithMantine } from './helpers';
import { LabStageHumidity } from '../components/lab/LabStageHumidity';
import { attention, cards } from '../components/overview/overviewModel';
import type { Instruments, LabHistory } from '../components/lab/data';
import { describe as describeItem } from '../components/portal/logic';
import type { TimelineItem } from '../types/portal';

const NOW = 5000;
const ok = (value: number) => ({ value, quality: 'ok', collected_unix_s: NOW - 1 });
const stale = (value: number) => ({ value, quality: 'stale', collected_unix_s: NOW - 60 });
const DRY = {
  stage_block_surface_c: ok(-4.5), enclosure_air_c: ok(15), enclosure_rh_pct: ok(3), enclosure_dewpoint_c: ok(-27), enclosure_frostpoint_c: ok(-24.6),
  stage_min_margin_k: ok(20.1), stage_margin_unc_k: ok(0.4), stage_margin_probe: ok(1), purge_slpm: ok(0.8), purge_valve_cmd: ok(1),
  purge_flow_confirmed: ok(1), purge_mode_code: ok(2), purge_phase_code: ok(4), purge_fault_count: ok(0), purge_dry: ok(1), purge_host_lost: ok(0),
};
const purge = { connected: true, identity: 'MH100-STAGE-PURGE fw 1.0', port: 'COM9', details: { Faults: 'none', 'Auto commissioned': 'yes' },
  probes: { s1: 'block top, 2 mm from capillary', air: 'cover, near outlet' } };
const TIMING = { channels: { stage_block_surface_c: { n_valid_readings: 300, update_interval_s: { median: 1.0, p95: 1.02, max: 1.1 }, latency_s: { median: 0.1, p95: 0.2, max: 0.3 },
  n_delayed: 0, gaps: [], clock_uncertainty_ms_max: 3, time_basis: ['device_acquisition'] } }, uncertainty_note: 'note', labspec: null };

function history(latest: Record<string, unknown>): LabHistory {
  const last = Object.fromEntries(Object.entries(latest).filter(([, r]) => (r as { quality: string }).quality === 'ok')
    .map(([k, r]) => [k, { value: (r as { value: number }).value, collected_unix_s: NOW - 1 }]));
  return { now: NOW, run: null, points: [{ t: NOW - 1, v: {} }], latest: latest as LabHistory['latest'], last_valid: last };
}

function stub(latest: Record<string, unknown>, inst: object = purge) {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const u = String(url);
    const body = u.includes('/api/lab/history') ? history(latest) : u.includes('/api/lab/instruments') ? { instruments: { purge: inst } }
      : u.includes('/api/lab/timing') ? TIMING : null;
    return { ok: body !== null, status: body ? 200 : 404, json: async () => body ?? { error: 'x', code: 'x' } } as Response;
  }));
}
const open = () => renderWithMantine(<MemoryRouter initialEntries={['/thermal/humidity']}><LabStageHumidity run={null} /></MemoryRouter>);

describe('Stage Humidity page', () => {
  beforeEach(() => sessionStorage.clear());
  afterEach(() => vi.unstubAllGlobals());

  it('shows the margin, the probe setting it, flow beside the valve command, probe locations and timing', async () => {
    stub(DRY);
    open();
    await waitFor(() => expect(screen.getByTestId('stage-margin')).toHaveTextContent('20.1'));
    expect(screen.getByTestId('stage-margin')).toHaveTextContent('Set by Block surface (s1) · ±0.4 K');
    expect(screen.getByTestId('stage-status')).toHaveTextContent('Dry');
    expect(screen.getByTestId('stage-flow')).toHaveTextContent('0.80');
    expect(screen.getByTestId('stage-flow')).toHaveTextContent('Valve commanded open');
    expect(screen.getByTestId('stage-dew')).toHaveTextContent('−27.0 / −24.6');
    expect(screen.getByTestId('stage-probes')).toHaveTextContent('block top, 2 mm from capillary');
    expect(screen.getByTestId('stage-probes')).toHaveTextContent('location not recorded');
    await waitFor(() => expect(screen.getByTestId('stage-timing')).toHaveTextContent('1.00 / 1.02 s'));
    expect(screen.getByTestId('stage-timing')).toHaveTextContent('board clock ±3 ms');
    expect(screen.getByTestId('stage-unavailable')).toHaveTextContent('ISCO CO₂ pump pressure');
    expect(screen.getByTestId('stage-unavailable')).toHaveTextContent('Reactor pressure');
    expect(screen.getByTestId('stage-unavailable')).toHaveTextContent('Chiller');
  });

  it('a fault withholds "dry" and shows the fault text', async () => {
    stub({ ...DRY, purge_fault_count: ok(1), purge_dry: ok(0) }, { ...purge, details: { Faults: 'valve open, no airflow' } });
    open();
    await waitFor(() => expect(screen.getByTestId('stage-status')).toHaveTextContent('Fault active: not shown as dry'));
    expect(screen.getByTestId('stage-faults')).toHaveTextContent('valve open, no airflow');
  });

  it('a stale block probe is a dash with its last valid time, never the old value', async () => {
    stub({ ...DRY, stage_block_surface_c: stale(-9.9) });
    open();
    await waitFor(() => expect(screen.getByTestId('stage-margin')).toHaveTextContent('20.1'));
    expect(screen.getByTestId('stage-block')).toHaveTextContent('—');
    expect(screen.getByTestId('stage-block')).not.toHaveTextContent('9.9');
  });

  it('without a purge controller nothing claims to be dry', async () => {
    stub({}, {});
    open();
    await waitFor(() => expect(screen.getByTestId('stage-status')).toHaveTextContent('No reading from the purge controller'));
    expect(screen.getByTestId('stage-margin')).toHaveTextContent('—');
  });
});

describe('Overview stage tile', () => {
  const inst = { purge } as unknown as Instruments;

  it('appears only once the purge controller is connected, with margin, probe, mode and flow', () => {
    expect(cards(history({}), null, false, false).map((c) => c.id)).not.toContain('ov-card-stage');
    const stage = cards(history(DRY), inst, false, false).find((c) => c.id === 'ov-card-stage')!;
    expect(stage.value).toBe('20.1');
    expect(stage.details.join(' ')).toContain('Dry · set by block surface');
    expect(stage.details.join(' ')).toContain('Purge Auto · valve open · 0.80 sL/min');
    expect(stage.link.to).toBe('/thermal/humidity');
  });

  it('raises a fault, commanded flow without airflow, a low margin and a silent probe', () => {
    const ids = (latest: Record<string, unknown>, i: object = inst) => attention(history(latest), i as Instruments, false, null, false).map((a) => a.id);
    expect(ids(DRY)).not.toContain('stage-fault');
    expect(ids({ ...DRY, purge_fault_count: ok(2) })).toContain('stage-fault');
    expect(ids({ ...DRY, purge_flow_confirmed: ok(0) })).toContain('stage-no-flow');
    expect(ids({ ...DRY, purge_dry: ok(0), stage_min_margin_k: ok(1.2) })).toContain('stage-margin');
    expect(ids({ ...DRY, stage_block_surface_c: stale(-4) })).toContain('stage-probe');
    expect(ids({}, {})).not.toContain('stage-stale');               // no purge controller fitted: nothing to report
  });
});

describe('Portal timeline', () => {
  const item = (kind: string, detail: Record<string, unknown>, source: TimelineItem['source'] = 'run') =>
    describeItem({ ts_utc: '2026-12-09T10:00:00.000+00:00', source, kind, step_index: null, detail } as TimelineItem);

  it('keeps the command, the board applying it and the first airflow apart, and labels arrival-only spectra', () => {
    expect(item('purge_command', { text: 'purge MANUAL low', received_utc: '2026-12-09T10:00:00.000+00:00' }).label).toBe('Purge command sent');
    expect(item('purge_first_airflow', { text: '0.80 slpm', acquired_utc: '2026-12-09T10:00:02.000+00:00' }).text).toContain('board time');
    expect(item('purge_ready_to_cool', { text: '' }).label).toBe('Purge ready to cool');
    expect(item('data_gap', { source: 'Stage purge controller', threshold_s: 3, last_reading_utc: '2026-12-09T10:00:00.000+00:00' }).label).toBe('Data gap: Stage purge controller');
    const arrival = item('spectrum_acquired', { file: 'raman/a.csv', acquired_utc: '2026-12-09T10:00:00.000+00:00', arrival_time_only: true }, 'evidence');
    expect(arrival.label).toBe('Spectrum (arrival time only)');
    expect(arrival.text).toContain("LabSpec's acquisition time unknown");
    expect(item('spectrum_acquired', { file: 'raman/b.l6s', acquired_utc: '2026-12-09T10:00:00.000+00:00', time_basis: 'labspec_acquired' }, 'evidence').label).toBe('Spectrum acquired');
  });
});
