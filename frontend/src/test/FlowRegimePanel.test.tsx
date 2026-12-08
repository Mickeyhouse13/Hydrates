import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { MantineProvider } from '@mantine/core';
import { FlowRegimePanel } from '../components/FlowRegimePanel';
import { portalApi } from '../utils/portalApi';

vi.mock('../utils/portalApi', () => ({ portalApi: { evidence: vi.fn(), observations: vi.fn(), residenceEstimates: vi.fn(), addObservation: vi.fn(), addResidenceEstimate: vi.fn() } }));
const wrap = (ui: React.ReactElement) => render(<MantineProvider><MemoryRouter>{ui}</MemoryRouter></MantineProvider>);

describe('FlowRegimePanel', () => {
  beforeEach(() => vi.clearAllMocks());
  it('needs a saved run and saves nothing without one', () => {
    wrap(<FlowRegimePanel runKey={null} />);
    expect(screen.getByTestId('flow-regime-none')).toBeTruthy();
    expect(portalApi.evidence).not.toHaveBeenCalled();
  });
  it('lists saved observations with the model result labelled separately and an open-frame link', async () => {
    vi.mocked(portalApi.evidence).mockResolvedValue({ ok: true, data: { evidence: [{ id: 'images/a.png', kind: 'image', file: 'images/a.png', original_filename: 'a.png' }] } } as never);
    vi.mocked(portalApi.observations).mockResolvedValue({ ok: true, data: { observations: [{ id: 1, kind: 'flow_regime', open_link: '/experiments/R1?tab=evidence&item=images%2Fa.png',
      data: { regime: 'taylor_slug', interval: null, model_prediction: { regime: 'bubbly', basis: 'x', label: 'model result' } } }] } } as never);
    vi.mocked(portalApi.residenceEstimates).mockResolvedValue({ ok: true, data: { estimates: [] } } as never);
    wrap(<FlowRegimePanel runKey="R1" />);
    const row = await waitFor(() => screen.getByTestId('flow-regime-saved'));
    expect(row.textContent).toContain('Observed: taylor slug');
    expect(row.textContent).toContain('model result: bubbly');
    expect(row.querySelector('a')?.getAttribute('href')).toContain('item=images');
  });
});
