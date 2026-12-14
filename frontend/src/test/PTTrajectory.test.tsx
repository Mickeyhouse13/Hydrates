import { afterEach, describe, it, expect, vi } from 'vitest';
import { screen, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { PTTrajectory } from '../pages/PTTrajectory';
import { renderWithMantine } from './helpers';
import type { NormalizedSample, ActiveConfig } from '../types/setup';
import type { SourceData } from '../hooks/useSourceData';
import type { LabRun } from '../types/runControl';
import { ptRecord } from './ptStagesFixture';

const sample: NormalizedSample = {
  source_mode: 'SIMULATION', config_revision: 3, seq: 1, elapsed_s: 1, source_timestamp_utc: null,
  delivered_unix_s: 1, rail_temperature_c: 5, upstream_pressure_bar: 80, pressure_basis: 'absolute', kind: 'simulated',
} as NormalizedSample;
const active = (usable: boolean): ActiveConfig => ({
  revision: 3, created_utc: '', activated_utc: '', mode: 'SIMULATION', n_samples: 0,
  config: { equilibrium_gate: { usable, reason: usable ? 'ok' : 'Pressure basis unknown' }, pressure_basis: usable ? 'absolute' : 'unknown' },
} as unknown as ActiveConfig);
const src = (over: Partial<SourceData> = {}): SourceData => ({
  initialized: true, status: 'receiving', mode: 'SIMULATION', revision: 3, filename: null, active: active(true),
  samples: [sample], latest: sample, complete: false, error: null, lastArrivalMs: Date.now(), reload: async () => {}, ...over,
});
const ui = (s: SourceData) => <MemoryRouter><PTTrajectory source={s} runId={null} mode="SIMULATION" /></MemoryRouter>;

describe('PTTrajectory (shared normalized path)', () => {
  it('shows the monitoring-only warning and normalized read-outs', () => {
    renderWithMantine(ui(src()));
    expect(screen.getByText(/does not control any hardware/i)).toBeInTheDocument();
    expect(screen.getByText('5.00')).toBeInTheDocument();
    expect(screen.getByText('80.00')).toBeInTheDocument();
    expect(screen.getByText('hydrate favored')).toBeInTheDocument();
    expect(screen.getByRole('img', { name: 'P-T phase diagram' })).toBeInTheDocument();
  });
  it('hides equilibrium and region when the pressure basis is not usable', () => {
    renderWithMantine(ui(src({ active: active(false) })));
    expect(screen.getByTestId('pt-no-eq')).toBeInTheDocument();
    expect(screen.queryByText('hydrate favored')).toBeNull();
  });
  it('points to Instrument Setup when there is no source', () => {
    renderWithMantine(ui(src({ status: 'no-source', mode: null, revision: null, active: null, samples: [], latest: null })));
    expect(screen.getByTestId('pt-no-source')).toBeInTheDocument();
  });
  it('loads the 7-step paper plan and switches to the capillary demo', () => {
    renderWithMantine(ui(src()));
    expect(screen.getByLabelText('Step 1 name')).toHaveValue('I1 · 1st water injection');
    fireEvent.click(screen.getByText('Capillary demo'));
    expect(screen.getByLabelText('Step 1 name')).toHaveValue('Pressurize');
  });
  it('uses the CO2 curve for a CO2 run and shows its stages, with the rehearsal plan folded away', async () => {
    vi.stubGlobal('fetch', vi.fn(async (u: string) => ({ ok: true, status: 200, json: async () => (String(u).includes('pt-stages') ? ptRecord() : String(u).includes('equilibrium')
      ? { gas: 'CO2', t_c: [1.5, 6.2, 9.8], p_bar: [15, 26.5, 44.5], model: { id: 'm', version: '1', reference: 'CO2 model' } } : { record: { annotations: [] }, tracking: null, history: [] }) }) as Response));
    const run = { run_id: 'r1', meta: { gas: 'CO2' }, status: 'not_started', started_utc: null, source: { mode: 'SIMULATION', bound_revision: 3, mismatch: false }, events: [] } as unknown as LabRun;
    const co2 = { ...sample, rail_temperature_c: 3, upstream_pressure_bar: 26.5 };             // inside for CO2, outside for methane
    renderWithMantine(<MemoryRouter><PTTrajectory source={src({ samples: [co2], latest: co2 })} runId="r1" run={run} mode="SIMULATION" /></MemoryRouter>);
    expect(await screen.findByTestId('pt-stages')).toBeInTheDocument();
    expect(await screen.findByText('hydrate favored')).toBeInTheDocument();
    expect(screen.getAllByText('CO2 equilibrium (model)').length).toBe(2);
    expect(screen.queryByText(/Kamath/)).toBeNull();
    expect(screen.getByRole('button', { name: /Rehearsal plan/ })).toHaveAttribute('aria-expanded', 'false');
  });
});
afterEach(() => vi.unstubAllGlobals());
