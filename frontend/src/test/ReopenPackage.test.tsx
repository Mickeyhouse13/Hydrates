import { describe, it, expect, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { MantineProvider } from '@mantine/core';
import { MemoryRouter } from 'react-router-dom';
import { ReopenPackage } from '../pages/ReopenPackage';
import { packagesApi } from '../utils/packagesApi';
import type { ReopenedPackage } from '../types/packages';

vi.mock('../utils/packagesApi', () => ({ packagesApi: { list: vi.fn(), get: vi.fn(), reopen: vi.fn(), fileUrl: (id: string, p: string) => `/api/packages/${id}/file?path=${p}` } }));

const run = { run_id: 'r1', experiment_id: 'e1', title: 'Baseline', serial: 'MH100-20261211-101500Z-0001', status: 'completed',
  source: { mode: 'LAB_CONTROLLER' }, protocol: null, generated_utc: '2026-12-11T18:00:00Z' };
const P: ReopenedPackage = {
  id: 'abc123', reopened_utc: '2026-12-12T09:00:00Z', filename: 'run.zip', package_sha256: 'f'.repeat(64), read_only: true,
  integrity: { status: 'verified', evidence_files_checked: 9, run_files: 12 }, run,
  review: { verdicts: [{ outcome: 'hydrate onset', verdict: 'no_onset', reason: 'frost obscured the view after 10:20', actor: 'erfan', utc: '2026-12-11T17:00:00Z' }], onset_reviews: [] },
  onset: { final: { outcome: 'censored', found: false, censored_at_utc: '2026-12-11T10:20:00Z' } },
  eligibility: { run_id: 'r1', experiment_id: 'e1', key: 'r1', eligible: ['onset_review'], not_eligible: ['measured_subcooling'], onset_outcome: 'censored', note: '',
    evidence: { spectra: 8, frames: 0, usable_spectra: 8, usable_frames: 0, unreadable_spectra: [], spectra_without_time: [], frames_without_time: [], front_marks_timed: 0 },
    analyses: [{ analysis: 'onset_review', label: 'Onset review', eligible: true, reasons: [] },
      { analysis: 'measured_subcooling', label: 'Measured subcooling', eligible: false, reasons: ['pressure is not verified absolute reactor pressure'] }] },
  evidence: [{ path: 'evidence/raman/s1.csv', kind: 'raman', evidence_id: 'raman/s1.csv', acquired_utc: '2026-12-11T10:00:00Z', sha256: 'a'.repeat(64), observations: [] }],
  figures: [{ id: 3, title: 'Baseline temperature', created_utc: null, actor: null, data_file: 'run/figures/figure_3_data.csv', data_sha256: 'b'.repeat(64),
    series: [{ label: 'rail', run_id: 'r1', unit: '°C', t_aligned_s: [0, 10, 20], values: [5, 4, 3] }] }],
  missing_artifacts: [], experiment_files: 9, note: '',
};

describe('Reopen Run Package', () => {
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
    expect(screen.queryByRole('button', { name: /review|confirm|save/i })).toBeNull();          // nothing to change here
  });

  it('says when nothing has been reopened yet', async () => {
    vi.mocked(packagesApi.list).mockResolvedValue({ ok: true, data: { packages: [] } });
    render(<MantineProvider><MemoryRouter initialEntries={['/packages']}><ReopenPackage /></MemoryRouter></MantineProvider>);
    await waitFor(() => expect(screen.getByTestId('reopen-none')).toBeInTheDocument());
  });
});
