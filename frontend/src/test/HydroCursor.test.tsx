/** One time cursor across the Harvard and Bronkhorst charts: each channel's reading and when it was read, gaps left as gaps. */
import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest';
import { fireEvent, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { renderWithMantine } from './helpers';
import { LabHydrodynamics } from '../components/lab/LabHydrodynamics';
import { readAt } from '../components/lab/chartMath';

const T0 = 1_796_800_000;                                    // whole seconds, so frame times print as .0
const times = Array.from({ length: 10 }, (_, i) => T0 + i);
// the pump reading at +5 s was not valid; the meter was read 0.3 s before each frame, the pump 0.1 s before
const rate = times.map((_, i) => (i === 5 ? null : 0.25));
const flow = times.map((_, i) => -0.06 - i / 1000);
const points = times.map((t, i) => ({ t, v: { pump_rate_h2o_ul_min: rate[i], bronkhorst_water_mass_flow: flow[i] },
  c: { pump_rate_h2o_ul_min: rate[i] === null ? null : t - 0.1, bronkhorst_water_mass_flow: t - 0.3 } }));

function stub(calls: string[]) {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const u = String(url);
    calls.push(u);
    const body = u.includes('/api/lab/history') ? { now: times[9], run: 'r1', points, latest: {}, last_valid: {}, recorded: { run_id: 'r1', source_mode: 'LAB_CONTROLLER', source_label: 'Lab Controller', captured_utc: null, instruments: null } }
      : u.includes('/api/lab/instruments') ? { instruments: {} } : null;
    return { ok: !!body, status: body ? 200 : 404, json: async () => body ?? { error: 'x', code: 'x' } } as Response;
  }));
}
/** Click a chart at run time s (the chart spans T0..T0+9 s across viewBox x 56..984). */
function clickAt(chart: string, s: number) {
  const svg = screen.getByTestId(`${chart}-svg`);
  svg.getBoundingClientRect = () => ({ left: 0, top: 0, width: 1000, height: 190, right: 1000, bottom: 190, x: 0, y: 0, toJSON: () => ({}) });
  fireEvent.click(svg, { clientX: 56 + (s / 9) * 928, clientY: 50 });
}

describe('Hydrodynamics time cursor', () => {
  beforeEach(() => sessionStorage.clear());
  afterEach(() => vi.unstubAllGlobals());

  it('a cursor pinned on one chart is drawn on both and reads each channel with its own sample time', async () => {
    const calls: string[] = [];
    stub(calls);
    renderWithMantine(<MemoryRouter initialEntries={['/hydrodynamics?run=r1']}><LabHydrodynamics run={null} /></MemoryRouter>);
    await waitFor(() => expect(screen.getByTestId('lab-chart-rate-svg')).toBeInTheDocument());
    expect(screen.getByTestId('hydro-cursor-rate-idle')).toBeInTheDocument();   // rows hold their place: the charts never shift on hover
    expect(calls.find((c) => c.includes('/api/lab/history'))).toContain('times=pump_rate_h2o_ul_min%2Cbronkhorst_water_mass_flow');
    clickAt('lab-chart-rate', 3.4);
    expect(screen.getByTestId('lab-chart-rate-cursor')).toBeInTheDocument();
    expect(screen.getByTestId('lab-chart-flow-cursor')).toBeInTheDocument();
    const rateRow = screen.getByTestId('hydro-cursor-rate'), flowRow = screen.getByTestId('hydro-cursor-flow');
    expect(rateRow).toHaveAttribute('data-state', 'reading');
    expect(rateRow).toHaveTextContent('0.250 µL/min');
    expect(rateRow).toHaveTextContent(/:\d\d\.9/);                             // pump read at T0+2.9 s, frame T0+3.0
    expect(flowRow).toHaveTextContent('−0.063 g/h');
    expect(flowRow).toHaveTextContent(/:\d\d\.7/);                             // meter read at T0+2.7 s
    expect(screen.getByTestId('hydro-cursor-time')).toHaveTextContent('+3.4 s into the run');
    // the pump's invalid reading stays a gap at the cursor; the meter still reads
    clickAt('lab-chart-flow', 5.5);
    expect(screen.getByTestId('hydro-cursor-rate')).toHaveAttribute('data-state', 'gap');
    expect(screen.getByTestId('hydro-cursor-rate')).toHaveTextContent('No valid reading (gap)');
    expect(screen.getByTestId('hydro-cursor-flow')).toHaveAttribute('data-state', 'reading');
    expect(screen.getAllByTestId('lab-chart-rate-gap').length).toBe(1);        // and the chart keeps its gap
    fireEvent.click(screen.getByTestId('hydro-cursor-clear'));
    expect(screen.queryByTestId('lab-chart-rate-cursor')).toBeNull();
    expect(screen.queryByTestId('hydro-cursor-rate')).toBeNull();
    expect(screen.getByTestId('hydro-cursor-flow-idle')).toBeInTheDocument();
  });

  it('reads the sample at or before the cursor and reports missing samples as a gap, not the last value', () => {
    const t = [0, 1, 2, 3, 20, 21, 22];                                       // no sample between 3 and 20 s
    const v = [1, 2, null, 4, 5, 6, 7];
    expect(readAt(t, v, null, 1.5)).toEqual({ state: 'reading', value: 2, frame: 1, collected: null });
    expect(readAt(t, v, null, 2.2)).toEqual({ state: 'gap', frame: 2 });
    expect(readAt(t, v, null, 10)).toEqual({ state: 'no-sample', since: 3 });
    expect(readAt(t, v, [0, 0.9, null, 2.9, 19.9, 20.9, 21.9], 21.5)).toEqual({ state: 'reading', value: 6, frame: 21, collected: 20.9 });
    expect(readAt(t, v, null, -1)).toEqual({ state: 'outside' });
    expect(readAt(t, v, null, 40)).toEqual({ state: 'no-sample', since: 22 });  // long after the last sample
  });
});
