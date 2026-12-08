import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { MantineProvider } from '@mantine/core';
import { RunStageMap } from '../components/RunStageMap';
import { portalApi } from '../utils/portalApi';

vi.mock('../utils/portalApi', () => ({ portalApi: { reactorMap: vi.fn(), evidence: vi.fn(), addLocation: vi.fn() } }));
const wrap = (ui: React.ReactElement) => render(<MantineProvider><MemoryRouter>{ui}</MemoryRouter></MantineProvider>);

describe('RunStageMap', () => {
  beforeEach(() => vi.clearAllMocks());
  it('saves nothing without a run', () => {
    wrap(<RunStageMap runKey={null} />);
    expect(screen.getByTestId('run-map-none')).toBeTruthy();
    expect(portalApi.reactorMap).not.toHaveBeenCalled();
  });
  it('shows the saved stage revision, hides superseded entries and links evidence', async () => {
    vi.mocked(portalApi.evidence).mockResolvedValue({ ok: true, data: { evidence: [] } } as never);
    vi.mocked(portalApi.reactorMap).mockResolvedValue({ ok: true, data: { run_id: 'R', coordinates: 'operator-entered', stage_revision: { id: 'revb-abc', label: 'Rev B', status: 'PLANNING_ONLY', n_files: 9 },
      locations: [
        { id: 1, superseded: true, kind: 'raman_spot', label: 'old', reference: 'inlet', x_mm: 10, evidence_id: null, open_link: null },
        { id: 2, superseded: false, kind: 'raman_spot', label: 'spot', reference: 'inlet', x_mm: 11, evidence_id: 'i', open_link: '/experiments/R?tab=evidence&item=i' }] } } as never);
    wrap(<RunStageMap runKey="R" />);
    await waitFor(() => screen.getByTestId('run-map-revision'));
    expect(screen.getByTestId('run-map-revision').textContent).toContain('revb-abc');
    const rows = screen.getAllByTestId('run-map-location');
    expect(rows).toHaveLength(1);
    expect(rows[0].querySelector('a')?.getAttribute('href')).toContain('tab=evidence');
  });
});
