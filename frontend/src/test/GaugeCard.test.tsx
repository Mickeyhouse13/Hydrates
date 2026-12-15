import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, screen, waitFor } from '@testing-library/react';
import { GaugeCard } from '../components/run/GaugeCard';
import { reminder } from '../components/run/gaugeModel';
import type { GaugeReading } from '../types/gauge';
import type { LabRun } from '../types/runControl';
import type { RunContext } from '../hooks/useRunContext';
import { renderWithMantine } from './helpers';

const gauge = { id: 'PG-1', location: 'outlet tee', unit: 'psig', range_max: 1000, division: 10, accuracy: 5, calibration_reference: 'c', calibrated_on: null, notes: null, reads_reactor: true, reference_only: [] as string[] };
const reading = (over: Partial<GaugeReading> = {}): GaugeReading => ({ id: 7, utc: '2026-12-14T10:00:00Z', read_by: 'Sam', value: 370, unit: 'psig', bar_abs: 26.5238, uncertainty_bar: 0.49,
  barometric_bar: 1.01325, barometric_assumed: true, gauge, withdrawn: null, reference_only: [], ...over });
const run = (readings: GaugeReading[] = [], status = 'running') => ({ run_id: 'r1', status, meta: { operator: 'Ada' }, gauge: { readings, due_utc: '2026-12-14T10:10:00Z', due_because: 'one is due every 10 min', interval_s: 600 } }) as unknown as LabRun;
let calls: [string, Record<string, unknown>][];
let gauges = [gauge];
const adopt = vi.fn();
const show = (r: LabRun) => renderWithMantine(<GaugeCard run={r} ctx={{ adopt } as unknown as RunContext} />);

describe('Reactor pressure by eye', () => {
  beforeEach(() => {
    calls = []; gauges = [gauge]; adopt.mockClear();
    vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.body) calls.push([String(url), JSON.parse(String(init.body))]);
      return { ok: true, status: 200, json: async () => (String(url).endsWith('/api/gauges') && !init?.body ? { gauges } : { run: run(), gauge }) } as Response;
    }));
  });
  afterEach(() => vi.unstubAllGlobals());

  it('logs what the gauge reads, and leaves the time and the conversion to the server', async () => {
    show(run());
    const box = await screen.findByTestId('gauge-value');
    fireEvent.change(box, { target: { value: '370' } });
    fireEvent.click(screen.getByTestId('gauge-log'));
    await waitFor(() => expect(adopt).toHaveBeenCalled());
    expect(calls[0][0]).toContain('/r1/gauge-readings');
    expect(calls[0][1]).toMatchObject({ gauge_id: 'PG-1', value: 370, barometric_bar: null, read_by: 'Ada' });
  });
  it('withdraws a wrong reading with a reason, and shows withdrawn ones as such', async () => {
    show(run([reading(), reading({ id: 8, withdrawn: 'typed 730 for 370' })]));
    expect(await screen.findByText('26.52 ± 0.49')).toBeInTheDocument();
    expect(screen.getByText('withdrawn: typed 730 for 370')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Withdraw' }));
    expect(screen.getByTestId('gauge-withdraw')).toBeDisabled();
    fireEvent.change(screen.getByTestId('gauge-withdraw-reason'), { target: { value: 'wrong gauge' } });
    fireEvent.click(screen.getByTestId('gauge-withdraw'));
    await waitFor(() => expect(calls[0]).toEqual([expect.stringContaining('/gauge-readings/7/withdraw'), { reason: 'wrong gauge' }]));
  });
  it('says when a gauge is for reference only, and closes when the run is over', async () => {
    gauges = [{ ...gauge, reference_only: ['no accuracy is stated'] }];
    show(run([], 'ended'));
    expect(await screen.findByTestId('gauge-reference-only')).toHaveTextContent('will not count as measured pressure: no accuracy is stated');
    expect(screen.getByTestId('gauge-value')).toBeDisabled();
  });
  it('counts down to the next reading', () => {
    const g = run().gauge;
    expect(reminder(g, Date.parse('2026-12-14T10:03:30Z'))).toEqual({ due: false, text: 'Next gauge reading in 7 min' });
    expect(reminder(g, Date.parse('2026-12-14T10:10:00Z'))).toEqual({ due: true, text: 'Gauge reading due: one is due every 10 min' });
    expect(reminder({ ...g!, due_utc: null }, 0)).toBeNull();
  });
});
