import { describe, it, expect, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MantineProvider } from '@mantine/core';
import { EligibilityCard } from '../components/portal/EligibilityCard';
import { portalApi } from '../utils/portalApi';
import { eligibilityFixture } from './eligibilityFixture';

vi.mock('../utils/portalApi', () => ({ portalApi: { eligibility: vi.fn() } }));

describe('Analysis eligibility', () => {
  it('shows each result with its status, reason codes, plain reasons and the context they were judged in', async () => {
    vi.mocked(portalApi.eligibility).mockResolvedValue({ ok: true, data: eligibilityFixture() } as never);
    render(<MantineProvider><EligibilityCard recKey="r1" /></MantineProvider>);
    await waitFor(() => expect(screen.getByTestId('eligibility-count')).toHaveTextContent('supports 2 of 5'));
    const rows = screen.getAllByTestId('eligibility-row');
    expect(rows.map((r) => r.dataset.analysis)).toEqual(['detectable_onset', 'front_propagation_rate', 'measured_subcooling', 'induction_statistics', 'planning_estimate']);
    const ms = rows.find((r) => r.dataset.analysis === 'measured_subcooling')!;
    expect(ms.dataset.status).toBe('not_eligible');
    expect(ms).toHaveTextContent('PRESSURE_NOT_VERIFIED');
    expect(ms).toHaveTextContent('no reactor pressure was recorded with this run');
    expect(ms).toHaveTextContent('measured at the TE controller sensor in the copper cold block');
    const onset = rows.find((r) => r.dataset.analysis === 'detectable_onset')!;
    expect(onset).toHaveTextContent('Right-censored at');
    expect(onset).toHaveTextContent('Induction time unavailable');
    expect(rows.find((r) => r.dataset.analysis === 'planning_estimate')!).toHaveTextContent('declared in the run');
    expect(screen.getByTestId('eligibility-context')).toHaveTextContent('Study cohort: included');
    expect(screen.getByTestId('eligibility')).toHaveTextContent('Rule eligibility-2');
  });

  it('marks results that need review and links a reason to its evidence', async () => {
    const e = eligibilityFixture();
    e.analyses[0] = { ...e.analyses[0], status: 'needs_review', eligible: false, codes: ['CANDIDATE_REJECTED_NO_OUTCOME'],
      reasons: [{ code: 'CANDIDATE_REJECTED_NO_OUTCOME', text: 'an automatic candidate was rejected (frost)', evidence: [{ kind: 'spectrum', id: 'raman/s5.csv' }] }] };
    vi.mocked(portalApi.eligibility).mockResolvedValue({ ok: true, data: { ...e, needs_review: ['detectable_onset'] } } as never);
    const go = vi.fn();
    render(<MantineProvider><EligibilityCard recKey="r1" onEvidence={go} /></MantineProvider>);
    await waitFor(() => expect(screen.getByTestId('eligibility-count')).toHaveTextContent('1 need review'));
    expect(screen.getAllByTestId('eligibility-row')[0].dataset.status).toBe('needs_review');
    fireEvent.click(screen.getByTestId('eligibility-evidence'));
    expect(go).toHaveBeenCalledWith({ kind: 'spectrum', id: 'raman/s5.csv' });
  });
});
