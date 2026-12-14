import { describe, it, expect, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MantineProvider } from '@mantine/core';
import { MemoryRouter } from 'react-router-dom';
import { ReopenPackage } from '../pages/ReopenPackage';
import { packagesApi } from '../utils/packagesApi';
import type { ReopenedPackage } from '../types/packages';
import { eligibilityFixture } from './eligibilityFixture';
import { ptRecord } from './ptStagesFixture';

vi.mock('../utils/packagesApi', () => ({ packagesApi: { list: vi.fn(), get: vi.fn(), reopen: vi.fn(), check: vi.fn(), fileUrl: (id: string, p: string) => `/api/packages/${id}/file?path=${p}` } }));

const run = { run_id: 'r1', experiment_id: 'e1', title: 'Baseline', serial: 'MH100-20261211-101500Z-0001', status: 'completed',
  source: { mode: 'LAB_CONTROLLER' }, protocol: null, generated_utc: '2026-12-11T18:00:00Z' };
const P: ReopenedPackage = {
  id: 'abc123', reopened_utc: '2026-12-12T09:00:00Z', filename: 'run.zip', package_sha256: 'f'.repeat(64), read_only: true,
  integrity: { status: 'verified', evidence_files_checked: 9, run_files: 12 }, run,
  review: { verdicts: [{ outcome: 'hydrate onset', verdict: 'no_onset', reason: 'frost obscured the view after 10:20', actor: 'erfan', utc: '2026-12-11T17:00:00Z' }], onset_reviews: [] },
  onset: { final: { outcome: 'censored', found: false, censored_at_utc: '2026-12-11T10:20:00Z' } },
  eligibility: eligibilityFixture(), pt_stages: ptRecord(),
  evidence: [{ path: 'evidence/raman/s1.csv', kind: 'raman', evidence_id: 'raman/s1.csv', acquired_utc: '2026-12-11T10:00:00Z', sha256: 'a'.repeat(64), observations: [] }],
  figures: [{ id: 3, title: 'Baseline temperature', created_utc: null, actor: null, data_file: 'run/figures/figure_3_data.csv', data_sha256: 'b'.repeat(64),
    series: [{ label: 'rail', run_id: 'r1', unit: '°C', t_aligned_s: [0, 10, 20], values: [5, 4, 3] }] }],
  missing_artifacts: [], experiment_files: 9, note: '',
};

describe('Open Run Package', () => {
  it('shows a reopened run read-only with its review, eligibility, evidence and figure as exported', async () => {
    vi.mocked(packagesApi.list).mockResolvedValue({ ok: true, data: { packages: [{ id: 'abc123', reopened_utc: P.reopened_utc, filename: 'run.zip', integrity: P.integrity, run }] } });
    vi.mocked(packagesApi.get).mockResolvedValue({ ok: true, data: P });
    render(<MantineProvider><MemoryRouter initialEntries={['/packages?package=abc123']}><ReopenPackage /></MemoryRouter></MantineProvider>);
    await waitFor(() => expect(screen.getByTestId('reopen-run')).toHaveTextContent('MH100-20261211-101500Z-0001'));
    expect(screen.getByText('Read-only')).toBeInTheDocument();
    expect(screen.getByTestId('reopen-integrity')).toHaveTextContent('9 files match the manifest');
    expect(screen.getByTestId('reopen-verdict')).toHaveTextContent('frost obscured the view');
    expect(screen.getByTestId('reopen-onset')).toHaveTextContent('censored');
    expect(screen.getByTestId('reopen-eligibility')).toHaveTextContent('pressure is not verified absolute reactor pressure');
    expect(screen.getAllByTestId('reopen-evidence-row')).toHaveLength(1);
    expect(screen.getAllByTestId('reopen-figure-series')).toHaveLength(1);
    expect(screen.getByTestId('reopen-figure-data')).toHaveAttribute('href', '/api/packages/abc123/file?path=run/figures/figure_3_data.csv');
    expect(screen.getByTestId('pt-stage-table')).toHaveTextContent('Hold and observe');
    expect(screen.getByText('spectrum at -4.7 min')).toHaveAttribute('href', '/api/packages/abc123/file?path=evidence/raman/s1.csv');
    expect(screen.queryByRole('button', { name: /review|confirm|save/i })).toBeNull();          // nothing to change here
  });

  it('says when nothing has been reopened yet', async () => {
    vi.mocked(packagesApi.list).mockResolvedValue({ ok: true, data: { packages: [] } });
    render(<MantineProvider><MemoryRouter initialEntries={['/packages']}><ReopenPackage /></MemoryRouter></MantineProvider>);
    await waitFor(() => expect(screen.getByTestId('reopen-none')).toBeInTheDocument());
  });

  const home = (over: object) => ({ ...P, home: { added: true, added_utc: '2026-12-12T09:00:01Z', run_id: 'r1', other_export_added: false, dependencies: [], ...over } });
  const show = (data: ReopenedPackage, onRun?: (id: string) => void) => {
    vi.mocked(packagesApi.list).mockResolvedValue({ ok: true, data: { packages: [] } });
    vi.mocked(packagesApi.get).mockResolvedValue({ ok: true, data });
    return render(<MantineProvider><MemoryRouter initialEntries={['/packages?package=abc123']}><ReopenPackage home onRun={onRun} /></MemoryRouter></MantineProvider>);
  };

  it('at home, opens the run in the workspace, names a run that is missing and compares with the package', async () => {
    vi.mocked(packagesApi.check).mockResolvedValue({ ok: true, data: { originals: 9, changed: [], reviewed_here: ['outcome_reviews.json'],
      eligibility_differs: [{ analysis: 'measured_subcooling', exported: 'eligible', here: 'not_eligible' }] } });
    const onRun = vi.fn();
    show(home({ dependencies: [{ used_by: 'figure', id: 4, title: 'Both coatings', run_id: 'r2', run_name: 'SBA-15 run', in_workspace: false }] }), onRun);
    await waitFor(() => expect(screen.getByTestId('home-open-run')).toHaveAttribute('href', '/experiments/r1'));
    expect(onRun).toHaveBeenCalledWith('r1');                                   // the other pages start from this run
    expect(screen.getByTestId('home-missing')).toHaveTextContent('Both coatings');
    expect(screen.getByTestId('home-missing')).toHaveTextContent('SBA-15 run (r2)');
    fireEvent.click(screen.getByTestId('home-check'));
    await waitFor(() => expect(screen.getByTestId('home-check-result')).toHaveTextContent('All 9 original files match the package; reviews made here'));
    expect(screen.getByTestId('home-check-result')).toHaveTextContent('measured subcooling: eligible when exported, not_eligible here');
  });

  it('at home, says why a package was not added and that nothing changed', async () => {
    show(home({ added: false, run_id: null, other_export_added: true }));
    await waitFor(() => expect(screen.getByTestId('home-card')).toHaveTextContent('holds a different record'));
    expect(screen.queryByTestId('home-open-run')).toBeNull();
    const pick = async (answer: Awaited<ReturnType<typeof packagesApi.reopen>>) => {
      vi.mocked(packagesApi.reopen).mockResolvedValueOnce(answer);
      fireEvent.change(document.querySelector('input[type=file]')!, { target: { files: [new File(['x'], 'run.zip')] } });
    };
    await pick({ ok: false, error: 'The package is damaged.' });
    await waitFor(() => expect(screen.getByTestId('reopen-message')).toHaveTextContent('The package is damaged. Nothing was added, and the runs already here were not changed.'));
    await pick({ ok: true, data: { package: P, duplicate: true, workspace: { status: 'conflict', message: 'Not added: already has run r1.', run_id: 'r1' } } });
    await waitFor(() => expect(screen.getByTestId('reopen-message')).toHaveTextContent('Not added: already has run r1.'));
  });
});
