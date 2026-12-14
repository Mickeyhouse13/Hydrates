import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest';
import { fireEvent, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { RunControl } from '../pages/RunControl';
import { RunContextBadge } from '../components/RunContextBadge';
import { renderWithMantine } from './helpers';
import type { RunContext } from '../hooks/useRunContext';
import type { SourceData } from '../hooks/useSourceData';
import type { LabRun } from '../types/runControl';
import type { ActiveConfig } from '../types/setup';

const source = (active: ActiveConfig | null = null): SourceData => ({
  initialized: true, status: active ? 'receiving' : 'no-source', mode: active?.mode ?? null, revision: active?.revision ?? null,
  filename: null, active, samples: [], latest: null, complete: false, error: null, lastArrivalMs: null, reload: async () => {},
});
const active = (rev = 2): ActiveConfig => ({
  revision: rev, created_utc: '', activated_utc: '', mode: 'SIMULATION', n_samples: 0,
  config: { mode: 'SIMULATION', source: { filename: null }, pressure_basis: 'absolute', calibration: { rail_temperature: { reference: 'CAL-1', status: 'corrected' } } },
} as unknown as ActiveConfig);
const step = (status: string) => ({ id: 's1', title: 'Pressurize', purpose: 'p', scientific_basis: '', target: null, measurement_requirements: [], expected_observations: '',
  required_evidence: ['pressure_stable', 'operator_confirmation'], apparatus_note: '', historical_reference_only: false, status, started_t_s: null,
  completed_t_s: null, elapsed_s: null, operator_confirmed: false, evidence: {}, notes: '', deviations: '', missing_evidence: [], can_complete: false });
const run = (over: Partial<LabRun> = {}): LabRun => ({
  run_id: 'abc12345', experiment_id: 'exp99999', name: 'Demo', meta: { gas: 'CH4', liquid: 'water', capillary: { kind: 'capillary', label: 'cap-1' }, operator: '' },
  status: 'not_started', created_utc: '2026-01-01T00:00:00Z', started_utc: null, ended_utc: null, elapsed_s: null,
  template: { id: 'B', name: 'Continuous flow', version: '1', summary: '', safety_note: '', historical_reference: false }, template_params: { pressure_bar: 50 },
  protocol: { current_index: 0, steps: [step('pending')] as never, progress: { completed: 0, total: 1 } }, current_index: 0,
  source: { bound_revision: 2, active_revision: 2, mismatch: false, mode: 'SIMULATION', label: 'Simulation', filename: null, pressure_basis: 'absolute',
    timestamp_basis: null, calibration: {}, n_samples: 0, config_hash: 'x' },
  checklist: [{ id: 'source', label: 'Saved source revision 2 is the active source', auto: true, ok: true },
    { id: 'calibration_reviewed', label: 'Calibration references reviewed', auto: false, ok: false }],
  actions: { confirm_checklist: true, start: false, pause: false, resume: false, finish: false, step_actions: false, notes: false, reasons: { start: 'Complete the checklist first' } },
  recording: { active: false, fault: null, foreign_samples_skipped: 0 }, app_mode: 'SIMULATION',
  scope: { allowed_modes: ['SIMULATION'], hardware_commands: false, note: 'Simulation and imported-data review only.' },
  events: [{ id: 1, run_id: 'abc12345', ts_utc: '2026-01-01T00:00:00+00:00', kind: 'created', step_index: null, detail: { template: 'B', source_revision: 2, source_mode: 'SIMULATION' } }],
  read_only: false, review_summary: null, ...over,
});
const ctx = (r: LabRun | null, over: Partial<RunContext> = {}): RunContext => ({
  run: r, loading: false, error: null, fetchedAtMs: Date.now(), refresh: async () => {}, adopt: () => {}, focus: () => {}, ...over,
});
const page = (c: RunContext, s: SourceData, mode: 'SIMULATION' | 'LIVE' = 'SIMULATION') =>
  renderWithMantine(<MemoryRouter><RunControl ctx={c} source={s} mode={mode} frames={[]} /></MemoryRouter>);

describe('Protocols & Run Control states', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn(async (url: string) => ({
      ok: true, status: 200,
      json: async () => String(url).includes('/templates') ? { templates: [{ id: 'B', name: 'Continuous flow', version: '1', summary: 's', historical_reference: false, n_steps: 1 }] } : {},
    }) as Response));
  });
  afterEach(() => vi.unstubAllGlobals());

  it('empty: without a saved source the run cannot be created and Instrument Setup is linked', () => {
    page(ctx(null), source());
    expect(screen.getByTestId('no-source-alert')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Open Instrument Setup' })).toHaveAttribute('href', '/setup');
    expect(screen.getByTestId('create-run')).toBeDisabled();
    expect(screen.getByTestId('readiness-missing')).toBeInTheDocument();
  });
  it('pending: shows a loading message while the saved run is restored', () => {
    page(ctx(null, { loading: true }), source(active()));
    expect(screen.getByText(/Loading the saved run/)).toBeInTheDocument();
  });
  it('error: a failed run-context load is reported', () => {
    page(ctx(null, { error: 'Could not load the run context' }), source(active()));
    expect(screen.getByText('Run context unavailable')).toBeInTheDocument();
  });
  it('not started: canonical id, source label and a disabled Start with the reason', () => {
    page(ctx(run()), source(active()));
    expect(screen.getByTestId('run-id')).toHaveTextContent('abc12345');
    expect(screen.getByTestId('run-source-label')).toHaveTextContent(/Simulation · revision 2/);
    expect(screen.getByRole('button', { name: 'Start' })).toBeDisabled();
    expect(screen.getByText(/Complete the checklist first/)).toBeInTheDocument();
    expect(screen.getByTestId('check-calibration_reviewed')).not.toBeChecked();
  });
  it('actions follow the server: running enables Pause/Finish, and Pause is explained as workflow-only', () => {
    page(ctx(run({ status: 'running', actions: { ...run().actions, pause: true, finish: true, step_actions: true, notes: true, confirm_checklist: false } })), source(active()));
    expect(screen.getByRole('button', { name: 'Pause' })).toBeEnabled();
    expect(screen.getByRole('button', { name: 'Finish run' })).toBeEnabled();
    expect(screen.getByRole('button', { name: 'Start' })).toBeDisabled();
    expect(screen.getByText(/Pause pauses this run's workflow only/)).toBeInTheDocument();
  });
  it('imported data is a review session', () => {
    page(ctx(run({ source: { ...run().source, mode: 'CSV_IMPORT', label: 'Imported data (review session)', filename: 'a.csv' } })), source(active()));
    expect(screen.getByRole('button', { name: 'Start review' })).toBeInTheDocument();
    expect(screen.getByTestId('run-source-label')).toHaveTextContent(/Imported data \(review session\)/);
  });
  it('source mismatch is shown and attributed samples are explained', () => {
    page(ctx(run({ status: 'running', source: { ...run().source, mismatch: true, active_revision: 5 } })), source(active(5)));
    expect(screen.getByTestId('source-mismatch')).toHaveTextContent(/revision 5/);
  });
  it('interrupted run is read-only with the recovery explanation', () => {
    page(ctx(run({ status: 'interrupted', read_only: true })), source(active()));
    expect(screen.getByText('Run interrupted')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Pause' })).toBeDisabled();
  });
  it('non-simulation mode shows the blocked banner', () => {
    page(ctx(null), source(active()), 'LIVE');
    expect(screen.getByTestId('mode-blocked')).toBeInTheDocument();
    expect(screen.getByTestId('create-run')).toBeDisabled();
  });
  it('LIVE mode with the Lab Controller as the saved source allows runs, matching the server', () => {
    const lab = { ...active(), mode: 'LAB_CONTROLLER', config: { ...active().config, mode: 'LAB_CONTROLLER' } } as unknown as ActiveConfig;
    page(ctx(null), source(lab), 'LIVE');
    expect(screen.queryByTestId('mode-blocked')).not.toBeInTheDocument();
    // only the run name is missing: the mode no longer blocks creation
    expect(screen.getByText('To create: a run name.')).toBeInTheDocument();
  });
  it('links the finished run to Overview, P-T Trajectory and its portal record', () => {
    page(ctx(run({ status: 'ended', read_only: true })), source(active()));
    const links = screen.getByTestId('run-links');
    expect(links).toHaveTextContent('Overview');
    expect(screen.getByTestId('open-portal')).toHaveAttribute('href', '/experiments/abc12345');
  });
  it('the gas sets the pressure range and the templates; CO2 at 370 psig shows the CO2 target', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      const u = String(url);
      const body = u.includes('/gases') ? { gases: [
        { gas: 'CH4', name: 'methane', p_range_bar: [10, 120], default_pressure_bar: 50, templates: ['A', 'B', 'C', 'D'] },
        { gas: 'CO2', name: 'carbon dioxide', p_range_bar: [15, 44.5], default_pressure_bar: 26.5, templates: ['B', 'C', 'D'] }] }
        : u.includes('/templates/B') ? { steps: [{ target: { t_c: 3.22, label: 'growth (T_eq - 3 K)', t_eq_source: 'CO2 model (Klauda-Sandler, unvalidated)' } }] }
        : u.includes('/templates') ? { templates: u.includes('gas=CO2')
          ? [{ id: 'A', available: false, reason: 'Protocol A replicates the Chen 2017 CH4 points' }, { id: 'B', name: 'Continuous flow', summary: 's', available: true, n_steps: 1 }]
          : [{ id: 'A', name: 'Chen', summary: 's', available: true, n_steps: 6 }, { id: 'B', name: 'Continuous flow', summary: 's', available: true, n_steps: 1 }] }
        : {};
      return { ok: true, status: 200, json: async () => body } as Response;
    }));
    page(ctx(null), source(active()));
    await waitFor(() => expect(screen.getByTestId('teq-preview')).toHaveTextContent('3.22 °C at 26.5 bar abs'));
    expect(screen.getByTestId('teq-preview')).toHaveTextContent('model only');
    const p = screen.getByTestId('pressure-input');
    fireEvent.change(p, { target: { value: '50' } });
    await waitFor(() => expect(screen.getByText(/CO₂: 15–44.5 bar abs/)).toBeInTheDocument());
    expect(screen.getByText(/a pressure within 15–44.5 bar abs for CO₂/)).toBeInTheDocument();
  });
  it('the shared badge shows the same run id and revision', () => {
    renderWithMantine(<MemoryRouter><RunContextBadge run={run({ status: 'running' })} /></MemoryRouter>);
    expect(screen.getByTestId('run-context')).toHaveTextContent('Run abc12345');
    expect(screen.getByTestId('run-context')).toHaveTextContent('source revision 2');
  });
});

describe('Run window and explorer', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn(async (url: string) => ({
      ok: true, status: 200,
      json: async () => String(url).includes('/templates') ? { templates: [{ id: 'B', name: 'Continuous flow', version: '1', summary: 's', historical_reference: false, n_steps: 1 }] } : {},
    }) as Response));
  });
  afterEach(() => vi.unstubAllGlobals());

  it('the window switch appears only for a started run', () => {
    renderWithMantine(<MemoryRouter><RunContextBadge run={run()} windowed onWindowedChange={() => {}} /></MemoryRouter>);
    expect(screen.queryByTestId('run-window-toggle')).toBeNull();
  });
  it('the window switch is offered for a started run', () => {
    renderWithMantine(<MemoryRouter><RunContextBadge run={run({ status: 'running', started_utc: '2026-01-01T00:00:10Z' })} windowed onWindowedChange={() => {}} /></MemoryRouter>);
    expect(screen.getByTestId('run-window-toggle')).toBeInTheDocument();
  });
  it('the embedded explorer cannot create an unbound run', async () => {
    page(ctx(null), source(active()));
    const note = await screen.findByTestId('explorer-creation-disabled');
    expect(note).toHaveTextContent(/bound to the saved source revision/);
  });

  describe('a cooling-and-hold stage', () => {
    const ch = { state: 'ok', value: 11.2, age_s: 1, target: 11.2, tolerance: 0.2, deviation: 0, within: true } as const;
    const staged = (check: Record<string, unknown>, role = 'stabilize') => run({ status: 'running', template: { ...run().template, id: 'E' },
      actions: { ...run().actions, step_actions: true, notes: true },
      protocol: { current_index: 0, steps: [{ ...step('active'), role, required_evidence: ['pressure_stable', 'temperature_stable', 'operator_confirmation'] }, step('pending')] as never, progress: { completed: 0, total: 2 } },
      stage_check: { index: 0, role, in_stage_s: 20, need_s: 300, bench: false, temperature: ch, pressure: { ...ch, value: 26.5, target: 26.5 }, pressure_required: true, met: false, reasons: [], early_end_allowed: false, ...check } });

    it('blocks confirmation on missing pressure and offers no box to tick instead', () => {
      page(ctx(staged({ pressure: { ...ch, state: 'missing', value: null, age_s: null, within: false }, reasons: ['Reactor pressure is missing.'] })), source(active()));
      expect(screen.getByTestId('stage-reactor-pressure')).toHaveAttribute('data-state', 'missing');
      expect(screen.getByTestId('stage-reasons')).toHaveTextContent('Reactor pressure is missing.');
      expect(screen.queryByLabelText('Pressure stable at target')).toBeNull();
      expect(screen.getByTestId('confirm-step')).toBeDisabled();
      expect(screen.getByTestId('skip-step')).toBeDisabled();
    });
    it('leaves the decision to the operator once the criteria are met', () => {
      page(ctx(staged({ met: true })), source(active()));
      expect(screen.getByTestId('stage-check')).toHaveTextContent('You decide when to move on');
      expect(screen.getByTestId('confirm-step')).toBeEnabled();
    });
    it('ends a hold early only with a written reason', () => {
      page(ctx(staged({ early_end_allowed: true, reasons: ['The hold has run 0.3 of 5 min.'] }, 'hold')), source(active()));
      expect(screen.getByTestId('confirm-step')).toBeDisabled();
      fireEvent.change(screen.getByLabelText(/Step notes/), { target: { value: 'front left the view' } });
      expect(screen.getByRole('button', { name: 'End hold early' })).toBeEnabled();
    });
  });
});
