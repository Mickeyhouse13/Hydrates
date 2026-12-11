import { describe, it, expect, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { MantineProvider } from '@mantine/core';
import { EligibilityCard } from '../components/portal/EligibilityCard';
import { portalApi } from '../utils/portalApi';
import type { Eligibility } from '../types/eligibility';

vi.mock('../utils/portalApi', () => ({ portalApi: { eligibility: vi.fn() } }));

const E: Eligibility = {
  run_id: 'r1', experiment_id: 'e1', key: 'r1', eligible: ['onset_review', 'planning_estimate'],
  not_eligible: ['measured_subcooling', 'induction_statistics', 'pressure_comparison', 'front_propagation_rate'], onset_outcome: 'inconclusive', note: '',
  evidence: { spectra: 8, frames: 0, usable_spectra: 7, usable_frames: 0, unreadable_spectra: ['raman/x.csv'], spectra_without_time: [], frames_without_time: [], front_marks_timed: 0 },
  analyses: [
    { analysis: 'onset_review', label: 'Onset review (Raman or optical)', eligible: true, reasons: [], notes: ['1 unreadable spectra are not used'] },
    { analysis: 'measured_subcooling', label: 'Measured subcooling and induction clock', eligible: false,
      reasons: ['pressure is not verified absolute reactor pressure: no reactor pressure was recorded with this run'] },
    { analysis: 'induction_statistics', label: 'Induction-time statistics (reviewed)', eligible: false, reasons: ['Run Review verdict inconclusive: frost'] },
    { analysis: 'pressure_comparison', label: 'Pressure-conditioned comparisons', eligible: false, reasons: ['pressure is not verified'] },
    { analysis: 'front_propagation_rate', label: 'Front propagation rate', eligible: false, reasons: ['0 front marks on frames with acquisition times; at least 3 are needed'] },
    { analysis: 'planning_estimate', label: 'Planning estimate', eligible: true, reasons: [], basis: 'declared' },
  ],
};

describe('Analysis eligibility', () => {
  it('lists every analysis, and for each one the run does not qualify for, the reason', async () => {
    vi.mocked(portalApi.eligibility).mockResolvedValue({ ok: true, data: E } as never);
    render(<MantineProvider><EligibilityCard recKey="r1" /></MantineProvider>);
    await waitFor(() => expect(screen.getByTestId('eligibility-count')).toHaveTextContent('qualifies for 2 of 6'));
    const rows = screen.getAllByTestId('eligibility-row');
    expect(rows).toHaveLength(6);
    const ms = rows.find((r) => r.dataset.analysis === 'measured_subcooling')!;
    expect(ms.dataset.eligible).toBe('no');
    expect(ms).toHaveTextContent('no reactor pressure was recorded with this run');
    expect(rows.find((r) => r.dataset.analysis === 'onset_review')!.dataset.eligible).toBe('yes');
    expect(rows.find((r) => r.dataset.analysis === 'planning_estimate')!).toHaveTextContent('planning only, never a measurement');
    expect(screen.getByTestId('eligibility')).toHaveTextContent('7 of 8 spectra');
  });
});
