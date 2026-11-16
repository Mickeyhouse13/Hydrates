import { describe, it, expect, vi, beforeEach } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import { MethodComparison } from '../pages/MethodComparison';
import { renderWithMantine } from './helpers';
import { protocolApi } from '../utils/api';

vi.mock('../utils/api', async () => {
  const actual = await vi.importActual<typeof import('../utils/api')>('../utils/api');
  return { ...actual, protocolApi: { ...actual.protocolApi, comparison: vi.fn() } };
});

const ROWS = [
  { dimension: 'Reactor material / construction', chen_2017: 'Silicon, bonded Pyrex', mh100: 'Fused-silica capillary', note: 'different conductivity', basis: 'published vs design-target' },
  { dimension: 'Flow regime', chen_2017: 'Annular flow', mh100: 'Taylor (slug) flow', note: 'not assumed annular', basis: 'published vs model' },
  { dimension: 'Hydrate propagation velocity', chen_2017: '3.1-196.3 um/s', mh100: 'Not predicted here', note: 'benchmark, never a prediction', basis: 'published only' },
];

describe('MethodComparison', () => {
  beforeEach(() => {
    vi.mocked(protocolApi.comparison).mockResolvedValue({ rows: ROWS } as any);
  });

  it('renders the comparison table with Chen vs MH-100 columns', async () => {
    renderWithMantine(<MethodComparison />);
    await waitFor(() => expect(screen.getByText('Flow regime')).toBeInTheDocument());
    expect(screen.getByText('Annular flow')).toBeInTheDocument();
    expect(screen.getByText('Taylor (slug) flow')).toBeInTheDocument();
  });

  it('never claims the published propagation rate transfers to MH-100', async () => {
    renderWithMantine(<MethodComparison />);
    await waitFor(() => expect(screen.getByText('Hydrate propagation velocity')).toBeInTheDocument());
    expect(screen.getByText('Not predicted here')).toBeInTheDocument();
  });

  it('shows the apparatus-dependence warning banner', async () => {
    renderWithMantine(<MethodComparison />);
    await waitFor(() => expect(screen.getByText(/apparatus-dependent/)).toBeInTheDocument());
  });
});
