/** Regression tests for what the user sees and does on pages whose effects are being restructured for lint
 * (Hydrodynamics, HydrateGrowth, ReactorMap). They pin the request pattern and the visible results. */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { screen, waitFor, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import type { TelemetryFrame } from '../types';
import { renderWithMantine } from './helpers';

const calls: string[] = [];
vi.mock('../utils/api', async () => {
  const actual = await vi.importActual<typeof import('../utils/api')>('../utils/api');
  return { ...actual, get: vi.fn(async (path: string) => {
    calls.push(path);
    if (path.startsWith('/api/analysis/hydro')) return { hydro: { u_mm_s: 12.34, beta: 0.456, regime: 'taylor', basis: 'basis-text' } };
    if (path.startsWith('/api/analysis/restriction')) return { available: false, restriction: null, reason: 'no validated restriction' };
    if (path.startsWith('/api/analysis/equilibrium')) return { t_eq_c: 9.87, p_bar: Number(new URL('http://x' + path).searchParams.get('p_bar')), kind: 'calc' };
    if (path.startsWith('/api/analysis/solubility')) return { c_star_mol_m3: 321.5, p_bar: 80, extrapolated: false };
    if (path.startsWith('/api/analysis/nucleation')) return { p_bar: 80, subcooling_k: 2, j_rate: 1, t_ind_s: 5, kind: 'model' };
    if (path.startsWith('/api/analysis/fluid_temperature')) return { t_fluid_c: 6.5, kind: 'estimated' };
    throw new Error('unexpected ' + path);
  }) };
});

import { Hydrodynamics } from '../pages/Hydrodynamics';
import { ReferenceModels } from '../components/growth/ReferenceModels';
import { ReactorMap } from '../pages/ReactorMap';

const frame = (t: number, tRail: number | null, pUp: number | null): TelemetryFrame => ({ t_s: t, mode: 'SIMULATION', experiment_id: null, recording: false,
  values: {
    ...(tRail !== null ? { t_rail_c: { t_s: t, channel: 't_rail_c', value: tRail, kind: 'measured', quality: 'ok', source: 's' } } : {}),
    ...(pUp !== null ? { p_up_bar: { t_s: t, channel: 'p_up_bar', value: pUp, kind: 'measured', quality: 'ok', source: 's' } } : {}),
  } }) as unknown as TelemetryFrame;
const count = (prefix: string) => calls.filter((c) => c.startsWith(prefix)).length;

beforeEach(() => { calls.length = 0; });

describe('Hydrodynamics', () => {
  it('loads the flow model and the restriction status once on open, and re-requests only on the buttons', async () => {
    renderWithMantine(<Hydrodynamics frames={[]} />);
    await waitFor(() => expect(screen.getByText(/12\.34 mm\/s/)).toBeInTheDocument());
    expect(screen.getByText('taylor')).toBeInTheDocument();
    expect(screen.getByText('no validated restriction')).toBeInTheDocument();
    expect(calls).toContain('/api/analysis/hydro?q_g_ul_min=1.84&q_l_ul_min=1');
    expect(count('/api/analysis/hydro')).toBe(1);
    expect(count('/api/analysis/restriction')).toBe(1);
    fireEvent.change(screen.getByLabelText('q_g (µL/min)'), { target: { value: '3' } });
    await new Promise((r) => setTimeout(r, 50));
    expect(count('/api/analysis/hydro')).toBe(1);                         // editing alone does not request
    fireEvent.click(screen.getByRole('button', { name: 'Calculate' }));
    await waitFor(() => expect(count('/api/analysis/hydro')).toBe(2));
    expect(calls.filter((c) => c.startsWith('/api/analysis/hydro')).at(-1)).toBe('/api/analysis/hydro?q_g_ul_min=3&q_l_ul_min=1');
    fireEvent.click(screen.getByRole('button', { name: 'Refresh' }));
    await waitFor(() => expect(count('/api/analysis/restriction')).toBe(2));
    expect(count('/api/analysis/hydro')).toBe(2);
  });
});

describe('Hydrate Growth reference models', () => {
  it('computes the calculator on open, re-computes only on Calculate, and never mixes it with the live subcooling', async () => {
    renderWithMantine(<MemoryRouter><ReferenceModels frames={[]} /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText(/T_eq = 9\.87 °C at 80 bar/)).toBeInTheDocument());
    expect(count('/api/analysis/equilibrium')).toBe(1);                   // no live pressure: no live request
    expect(count('/api/analysis/solubility')).toBe(1);
    expect(count('/api/analysis/nucleation')).toBe(1);
    expect(count('/api/analysis/fluid_temperature')).toBe(0);             // no sample: no fluid estimate
    fireEvent.change(screen.getByLabelText('Pressure (bar)'), { target: { value: '90' } });
    await new Promise((r) => setTimeout(r, 50));
    expect(count('/api/analysis/equilibrium')).toBe(1);
    fireEvent.click(screen.getByRole('button', { name: 'Calculate' }));
    await waitFor(() => expect(screen.getByText(/at 90 bar/)).toBeInTheDocument());
    expect(calls).toContain('/api/analysis/equilibrium?p_bar=90');
  });

  it('follows the live sample: fluid estimate per new sample time, live equilibrium per half-bar pressure bin', async () => {
    const { rerender } = renderWithMantine(<MemoryRouter><ReferenceModels frames={[frame(1, 8, 80.2)]} /></MemoryRouter>);
    await waitFor(() => expect(count('/api/analysis/fluid_temperature')).toBe(1));
    expect(calls).toContain('/api/analysis/fluid_temperature?t_rail_c=8');
    await waitFor(() => expect(calls).toContain('/api/analysis/equilibrium?p_bar=80'));          // live bin 80.2 -> 80.0
    await waitFor(() => expect(screen.getByText("3.4 K")).toBeInTheDocument());                // subcooling = 9.87 - 6.5
    rerender(<MemoryRouter><ReferenceModels frames={[frame(1, 8, 80.2), frame(2, 7, 80.3)]} /></MemoryRouter>);
    await waitFor(() => expect(count('/api/analysis/fluid_temperature')).toBe(2));
    expect(calls).toContain('/api/analysis/fluid_temperature?t_rail_c=7');
    const liveEq = calls.filter((c) => c === '/api/analysis/equilibrium?p_bar=80').length;
    expect(liveEq).toBeGreaterThanOrEqual(2);                                                    // calculator 80 + live 80
    rerender(<MemoryRouter><ReferenceModels frames={[frame(1, 8, 80.2), frame(2, 7, 80.3), frame(3, 7, 82.7)]} /></MemoryRouter>);
    await waitFor(() => expect(calls).toContain('/api/analysis/equilibrium?p_bar=82.5'));
  });
});

describe('ReactorMap', () => {
  it('re-runs the simulation only when asked, with the inputs that were set', async () => {
    renderWithMantine(<MemoryRouter><ReactorMap /></MemoryRouter>);
    const range = () => screen.getByText(/Final hydrate saturation range/).textContent;
    await waitFor(() => expect(screen.getByText(/Final hydrate saturation range/)).toBeInTheDocument(), { timeout: 20000 });
    const first = range();
    fireEvent.change(screen.getByLabelText('Duration (h)'), { target: { value: '2' } });
    await new Promise((r) => setTimeout(r, 300));
    expect(range()).toBe(first);                                               // editing alone does not re-run
    fireEvent.click(screen.getByRole('button', { name: /Run simulation/ }));
    await waitFor(() => expect(range()).not.toBe(first), { timeout: 20000 });  // the new duration was used
  }, 60000);
});
