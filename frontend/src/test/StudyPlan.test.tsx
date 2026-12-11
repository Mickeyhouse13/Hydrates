import { describe, it, expect, vi, afterEach } from 'vitest';
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { StudyPlanCard, RunStudyCard, type StudyChoice } from '../components/run/StudyPlanCard';
import { RunReadinessCard } from '../components/run/RunReadinessCard';
import { renderWithMantine } from './helpers';
import type { LabRun } from '../types/runControl';
import type { Study, StudyList } from '../types/study';

const STUDY: Study = {
  id: 'SBA15-vs-glass', title: 'Does SBA-15 shorten induction?', revision: 2, created_utc: '', closed_utc: null,
  research_question: 'Is the induction time in SBA-15 capillaries shorter than in bare glass at 3 K subcooling?',
  comparison: { factor: 'coating', held_constant: 'CO₂, 26.5 bar abs', groups: [
    { label: 'bare glass', capillary_ids: ['GL-01'] }, { label: 'SBA-15', capillary_ids: ['SBA15-01'], coating_batch: 'B-2026-11' }] },
  reuse_cycles: { min: 1, max: 3 }, planned_hold_min: 120, time_zero: { rule: 'stability_zone_entry' },
  outcomes: [{ name: 'hydrate onset', evidence: ['raman_spectra', 'temperature_record'] }],
  runs: 3, runs_per_group: { 'bare glass': 2, 'SBA-15': 1 },
};
const LIST: StudyList = {
  studies: [STUDY, { ...STUDY, id: 'old', title: 'Closed one', closed_utc: '2026-12-01T00:00:00Z' }],
  factors: { coating: 'Coating', gas: 'Guest gas' },
  time_zero_rules: { stability_zone_entry: 'stability zone', step_start: 'step start', run_start: 'run start' },
  evidence_kinds: { raman_spectra: 'Raman spectra', microscope_images: 'Microscope images', temperature_record: 'Temperature', pressure_record: 'Reactor pressure' },
};

function stub(routes: Record<string, unknown>, calls: { url: string; init?: RequestInit }[] = []) {
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    calls.push({ url: String(url), init });
    const key = Object.keys(routes).find((k) => String(url).includes(k));
    const body = key ? routes[key] : {};
    const status = (body as { __status?: number })?.__status ?? 200;
    return { ok: status < 400, status, statusText: '', json: async () => body } as Response;
  }));
  return calls;
}

describe('Study plan above individual runs', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('a new run is exploratory until a study and group are chosen; closed studies are not offered', async () => {
    stub({ '/api/studies': LIST });
    let choice: StudyChoice | null = null;
    const { rerender } = renderWithMantine(<StudyPlanCard value={null} onChange={(v) => { choice = v; }} />);
    expect(await screen.findByTestId('study-none-note')).toHaveTextContent('never ready for quantitative analysis');
    await screen.findByRole('option', { name: /SBA15-vs-glass/ });
    expect(screen.queryByRole('option', { name: /Closed one/ })).toBeNull();
    fireEvent.change(screen.getByTestId('study-select'), { target: { value: 'SBA15-vs-glass' } });
    expect(choice).toEqual({ id: 'SBA15-vs-glass', group: 'bare glass' });
    rerender(<StudyPlanCard value={{ id: 'SBA15-vs-glass', group: 'SBA-15' }} onChange={() => {}} />);
    const summary = await screen.findByTestId('study-plan-summary');
    expect(within(summary).getByTestId('study-question')).toHaveTextContent('shorter than in bare glass');
    expect(within(summary).getByTestId('study-group-SBA-15')).toHaveTextContent('batch B-2026-11 · SBA15-01 · 1 run');
    expect(summary).toHaveTextContent('Reuse cycles: 1–3');
    expect(summary).toHaveTextContent('Planned hold: 120 min');
    expect(summary).toHaveTextContent('hydrate onset needs: Raman spectra, temperature record');
  });

  it('a study is saved from the form, and the server says what is missing', async () => {
    const calls = stub({ '/api/studies': LIST });
    renderWithMantine(<StudyPlanCard value={null} onChange={() => {}} />);
    fireEvent.click(await screen.findByTestId('study-new'));
    fireEvent.change(screen.getByTestId('study-id'), { target: { value: 'S2' } });
    stub({ '/api/studies': { __status: 422, error: 'State the research question the study answers.', code: 'invalid_study' } }, calls);
    fireEvent.click(screen.getByTestId('study-save'));
    expect(await screen.findByTestId('study-error')).toHaveTextContent('State the research question');
    const sent = JSON.parse(String(calls.at(-1)!.init!.body));
    expect(sent).toMatchObject({ id: 'S2', time_zero: { rule: 'stability_zone_entry', step_id: null },
      outcomes: [{ name: 'hydrate onset', evidence: ['raman_spectra', 'temperature_record'] }] });
  });

  it('a run shows the plan it was created under, or says it is exploratory', () => {
    const { rerender } = renderWithMantine(<RunStudyCard study={{ id: 'SBA15-vs-glass', revision: 1, group: 'SBA-15', plan: STUDY, snapshot_utc: '' }} />);
    expect(screen.getByTestId('run-study-group')).toHaveTextContent('group: SBA-15');
    expect(screen.getByTestId('run-study')).toHaveTextContent('plan revision 1');
    rerender(<RunStudyCard study={null} />);
    expect(screen.getByTestId('run-study-none')).toHaveTextContent('Exploratory run');
  });

  it('ready to record and ready for quantitative analysis are shown separately, each unmet item with its reason', async () => {
    stub({ '/readiness': {
      run_id: 'r1', record: { ready: true, recorded: false, reason: null },
      analysis: { ready: false, study: { id: 'S', revision: 1, group: 'bare glass', title: 't' }, items: [
        { id: 'study', label: 'Part of a study plan', state: 'ok', reason: null },
        { id: 'measured', label: 'Measured readings (not simulation)', state: 'missing', reason: 'Simulated readings never enter a comparison.' },
        { id: 'hold', label: 'Observed for the planned hold (120 min)', state: 'pending', reason: 'Judged when the run ends.' }] },
    } });
    const r = { run_id: 'r1', status: 'not_started', events: [], checklist: [] } as unknown as LabRun;
    renderWithMantine(<RunReadinessCard run={r} />);
    await waitFor(() => expect(screen.getByTestId('ready-record')).toHaveTextContent('yes'));
    expect(screen.getByTestId('ready-analysis')).toHaveTextContent('not yet');
    expect(screen.getByTestId('ready-item-measured')).toHaveAttribute('data-state', 'missing');
    expect(screen.getByTestId('ready-item-measured')).toHaveTextContent('Simulated readings never enter a comparison.');
    expect(screen.getByTestId('ready-item-hold')).toHaveAttribute('data-state', 'pending');
  });

  it('an unexpected reply is reported instead of breaking the page', async () => {
    stub({});
    renderWithMantine(<RunReadinessCard run={{ run_id: 'r1', status: 'ended', events: [], checklist: [] } as unknown as LabRun} />);
    expect(await screen.findByText(/Readiness could not be read: unexpected reply/)).toBeInTheDocument();
  });
});
