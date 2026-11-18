import { describe, it, expect, vi, beforeEach } from 'vitest';
import { screen, waitFor, fireEvent } from '@testing-library/react';
import { ProtocolExplorer } from '../pages/ProtocolExplorer';
import { renderWithMantine } from './helpers';
import { protocolApi } from '../utils/api';

vi.mock('../utils/api', async () => {
  const actual = await vi.importActual<typeof import('../utils/api')>('../utils/api');
  return {
    ...actual,
    protocolApi: {
      listTemplates: vi.fn(),
      previewTemplate: vi.fn(),
      chenPressures: vi.fn(),
      comparison: vi.fn(),
      listRuns: vi.fn(),
      createRun: vi.fn(),
      getRun: vi.fn(),
      start: vi.fn(),
      pause: vi.fn(),
      resume: vi.fn(),
      end: vi.fn(),
      next: vi.fn(),
      previous: vi.fn(),
      goto: vi.fn(),
      attachEvidence: vi.fn(),
      confirm: vi.fn(),
      skip: vi.fn(),
      addNote: vi.fn(),
      deleteRun: vi.fn(),
      exportJsonUrl: vi.fn(() => '/export.json'),
      exportCsvUrl: vi.fn(() => '/export.csv'),
      exportSummaryUrl: vi.fn(() => '/export.txt'),
      equilibriumAnalysis: vi.fn(),
    },
  };
});

const TEMPLATES = [
  { id: 'A', name: 'Chen et al. (2017) Reference Method', version: '1.0', reference: 'ref', historical_reference: true, validated_for_mh100: false, summary: 'Historical replication summary', n_steps: 6 },
  { id: 'B', name: 'MH-100 Continuous-Flow Hydrate Formation', version: '1.0', reference: 'ref', historical_reference: false, validated_for_mh100: false, summary: 'Adapted method summary', n_steps: 6 },
  { id: 'C', name: 'Hydrate Phase-Equilibrium Measurement', version: '1.0', reference: 'ref', historical_reference: false, validated_for_mh100: false, summary: 'Equilibrium summary', n_steps: 6 },
  { id: 'D', name: 'Hydrate Growth and Propagation Measurement', version: '1.0', reference: 'ref', historical_reference: false, validated_for_mh100: false, summary: 'Growth summary', n_steps: 6 },
];

function makeRun(overrides: Partial<any> = {}) {
  return {
    run_id: 'run1',
    experiment_id: null,
    template: {
      id: 'B', name: 'MH-100 Continuous-Flow Hydrate Formation', version: '1.0', reference: 'ref',
      historical_reference: false, validated_for_mh100: false, summary: 'summary',
      safety_note: 'Guided monitoring and data recording only.',
    },
    status: 'running',
    current_index: 0,
    created_t_s: 0, ended_t_s: null, run_notes: '',
    progress: { completed: 0, total: 2, fraction: 0, current_index: 0 },
    steps: [
      {
        id: 'b1_prime', title: 'Prime and pressurize the capillary system', purpose: 'Wet the capillary.',
        scientific_basis: 'basis', target: null, measurement_requirements: ['p_up_bar'],
        expected_observations: 'Stable pressure.', required_evidence: ['pressure_stable', 'operator_confirmation'],
        apparatus_note: '', historical_reference_only: false, status: 'active',
        started_t_s: 0, completed_t_s: null, elapsed_s: 0, operator_confirmed: false,
        evidence: {}, notes: '', deviations: '', missing_evidence: ['pressure_stable', 'operator_confirmation'],
        can_complete: false,
      },
      {
        id: 'b2_flow', title: 'Establish flow', purpose: 'p', scientific_basis: 'b', target: null,
        measurement_requirements: [], expected_observations: 'e', required_evidence: ['operator_confirmation'],
        apparatus_note: '', historical_reference_only: false, status: 'pending',
        started_t_s: null, completed_t_s: null, elapsed_s: null, operator_confirmed: false,
        evidence: {}, notes: '', deviations: '', missing_evidence: ['operator_confirmation'], can_complete: false,
      },
    ],
    ...overrides,
  };
}

describe('ProtocolExplorer', () => {
  beforeEach(() => {
    vi.mocked(protocolApi.listTemplates).mockResolvedValue({ templates: TEMPLATES } as any);
    vi.mocked(protocolApi.chenPressures).mockResolvedValue({ pressures_bar: [30.0, 39.6, 49.5, 60.8, 71.5, 80.9] } as any);
  });

  it('shows the template selector before a run is created', async () => {
    renderWithMantine(<ProtocolExplorer frames={[]} mode="SIMULATION" />);
    await waitFor(() => expect(screen.getByText(/Create guided run/)).toBeInTheDocument());
    expect(screen.getByText(/Experimental Protocol Explorer/)).toBeInTheDocument();
  });

  it('creates a run and shows the first step with required evidence', async () => {
    vi.mocked(protocolApi.createRun).mockResolvedValue({ run: makeRun() } as any);
    renderWithMantine(<ProtocolExplorer frames={[]} mode="SIMULATION" />);
    await waitFor(() => expect(screen.getByText(/Create guided run/)).toBeInTheDocument());
    fireEvent.click(screen.getByText(/Create guided run/));
    await waitFor(() => expect(screen.getByText('Prime and pressurize the capillary system')).toBeInTheDocument());
    expect(screen.getByText(/Step 1 of 2/)).toBeInTheDocument();
    expect(screen.getByText('Pressure stable at target')).toBeInTheDocument();
  });

  it('disables "Confirm step complete" until required evidence is checked', async () => {
    vi.mocked(protocolApi.createRun).mockResolvedValue({ run: makeRun() } as any);
    renderWithMantine(<ProtocolExplorer frames={[]} mode="SIMULATION" />);
    await waitFor(() => expect(screen.getByText(/Create guided run/)).toBeInTheDocument());
    fireEvent.click(screen.getByText(/Create guided run/));
    await waitFor(() => expect(screen.getByText(/Confirm step complete/)).toBeInTheDocument());
    const confirmBtn = screen.getByText(/Confirm step complete/).closest('button')!;
    expect(confirmBtn).toBeDisabled();
  });

  it('enables confirm once evidence checkbox is checked, and calls confirm on click', async () => {
    const run = makeRun();
    vi.mocked(protocolApi.createRun).mockResolvedValue({ run } as any);
    const confirmedRun = makeRun({
      steps: [{ ...run.steps[0], status: 'completed', evidence: { pressure_stable: true, operator_confirmation: true }, can_complete: true, missing_evidence: [] }, run.steps[1]],
      progress: { completed: 1, total: 2, fraction: 0.5, current_index: 0 },
    });
    vi.mocked(protocolApi.confirm).mockResolvedValue({ run: confirmedRun } as any);

    renderWithMantine(<ProtocolExplorer frames={[]} mode="SIMULATION" />);
    await waitFor(() => expect(screen.getByText(/Create guided run/)).toBeInTheDocument());
    fireEvent.click(screen.getByText(/Create guided run/));
    await waitFor(() => expect(screen.getByText('Pressure stable at target')).toBeInTheDocument());

    fireEvent.click(screen.getByLabelText('Pressure stable at target'));
    const confirmBtn = await waitFor(() => {
      const btn = screen.getByText(/Confirm step complete/).closest('button')!;
      expect(btn).not.toBeDisabled();
      return btn;
    });
    fireEvent.click(confirmBtn);
    await waitFor(() => expect(protocolApi.confirm).toHaveBeenCalledWith('run1', true, '', ''));
  });

  it('shows elapsed time for a step that has started, and export links', async () => {
    const run = makeRun({
      steps: [
        { ...makeRun().steps[0], started_t_s: 10, completed_t_s: null, elapsed_s: 42 },
        makeRun().steps[1],
      ],
    });
    vi.mocked(protocolApi.createRun).mockResolvedValue({ run } as any);
    renderWithMantine(<ProtocolExplorer frames={[]} mode="SIMULATION" />);
    await waitFor(() => expect(screen.getByText(/Create guided run/)).toBeInTheDocument());
    fireEvent.click(screen.getByText(/Create guided run/));
    await waitFor(() => expect(screen.getByText(/42s/)).toBeInTheDocument());
    expect(protocolApi.exportJsonUrl).toHaveBeenCalledWith('run1');
    expect(protocolApi.exportCsvUrl).toHaveBeenCalledWith('run1');
    expect(protocolApi.exportSummaryUrl).toHaveBeenCalledWith('run1');
  });

  it('shows a Compute button for Protocol C runs and renders the equilibrium analysis', async () => {
    const runC = makeRun({
      template: {
        id: 'C', name: 'Hydrate Phase-Equilibrium Measurement', version: '1.0', reference: 'ref',
        historical_reference: false, validated_for_mh100: false, summary: 'summary',
        safety_note: 'Guided monitoring and data recording only.',
      },
    });
    vi.mocked(protocolApi.createRun).mockResolvedValue({ run: runC } as any);
    vi.mocked(protocolApi.equilibriumAnalysis).mockResolvedValue({
      analysis: {
        n_replicates: 3, replicate_temps_c: [8.15, 8.22, 8.18], measured_t_eq_c: 8.1833,
        measured_uncertainty_k: 0.035, model_t_eq_c: 8.48, model_source: 'P2F Klauda-Sandler (cached)',
        difference_vs_model_k: -0.30, chen2017_t_eq_c: 8.2, chen2017_source: 'Chen 2017 Table 1',
        difference_vs_chen2017_k: -0.017, csmgem_comparison: 'deferred -- CSMGem is licensed software',
      },
    } as any);

    renderWithMantine(<ProtocolExplorer frames={[]} mode="SIMULATION" />);
    await waitFor(() => expect(screen.getByText(/Create guided run/)).toBeInTheDocument());
    fireEvent.click(screen.getByText(/Create guided run/));
    await waitFor(() => expect(screen.getByText('Compute')).toBeInTheDocument());
    fireEvent.click(screen.getByText('Compute'));
    await waitFor(() => expect(protocolApi.equilibriumAnalysis).toHaveBeenCalledWith('run1'));
    await waitFor(() => expect(screen.getByText(/8.183/)).toBeInTheDocument());
  });

  it('shows a historical-reference warning for Protocol A', async () => {
    const runA = makeRun({
      template: {
        id: 'A', name: 'Chen et al. (2017) Reference Method', version: '1.0', reference: 'ref',
        historical_reference: true, validated_for_mh100: false, summary: 'summary',
        safety_note: 'Historical replication; not an approved MH-100 operating procedure.',
      },
    });
    vi.mocked(protocolApi.createRun).mockResolvedValue({ run: runA } as any);
    renderWithMantine(<ProtocolExplorer frames={[]} mode="SIMULATION" />);
    await waitFor(() => expect(screen.getByText(/Create guided run/)).toBeInTheDocument());
    fireEvent.click(screen.getByText(/Create guided run/));
    await waitFor(() => expect(screen.getByText(/not an approved MH-100 operating procedure/)).toBeInTheDocument());
  });
});
