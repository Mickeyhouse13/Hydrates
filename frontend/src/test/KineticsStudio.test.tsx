import { describe, it, expect, vi, beforeEach } from 'vitest';
import { screen, waitFor, fireEvent } from '@testing-library/react';
import { KineticsStudio, KineticsStudioPage } from '../pages/KineticsStudio';
import { MemoryRouter } from 'react-router-dom';
import { renderWithMantine } from './helpers';
import { kineticsApi } from '../utils/api';
import { portalApi } from '../utils/portalApi';

vi.mock('../utils/api', async () => {
  const actual = await vi.importActual<typeof import('../utils/api')>('../utils/api');
  return {
    ...actual,
    kineticsApi: {
      ...actual.kineticsApi,
      getFigure: vi.fn(),
      mh100Fit: vi.fn(),
      exportUrl: vi.fn(() => '/mock/export/url'),
    },
  };
});

const FIG_6B = {
  fig_id: '6b', title: 'Growth rate vs. subcooling',
  x_label: 'Subcooling delta-T [K]', y_label: 'Propagation rate [um/s]',
  series: [
    { name: '60.8 bar', x: [0.5, 1.0, 1.5], y: [10.0, 30.0, 60.0], provenance: 'Chen 2017 benchmark' },
  ],
  notes: ['Eq. 10 evaluated at the 6 published Table 2 pressures.'],
};

const FIG_8C_EMPTY = {
  fig_id: '8c', title: 'Residual diagnostics: measured vs. benchmark models',
  rows: [], notes: ['No MH-100 growth measurements supplied -- attach video_analysis evidence to completed Protocol D runs first.'],
};

describe('KineticsStudio', () => {
  beforeEach(() => {
    vi.mocked(kineticsApi.getFigure).mockImplementation(async (figId: string) => {
      if (figId === '8c') return { figure: FIG_8C_EMPTY } as any;
      return { figure: FIG_6B } as any;
    });
  });

  it('renders a figure with its title and provenance notes', async () => {
    renderWithMantine(<KineticsStudio initialFigure="6b" />);
    await waitFor(() => expect(screen.getByText('Growth rate vs. subcooling')).toBeInTheDocument());
    expect(screen.getByText(/Eq\. 10 evaluated at the 6 published/)).toBeInTheDocument();
  });

  it('switches figures and shows the "no measurements yet" note for Fig 8c instead of fabricating data', async () => {
    renderWithMantine(<KineticsStudio initialFigure="6b" />);
    await waitFor(() => expect(screen.getByText('Growth rate vs. subcooling')).toBeInTheDocument());
    fireEvent.click(screen.getByText('Fig 8(c) · Residuals'));
    await waitFor(() => expect(screen.getByText(/No MH-100 growth measurements supplied/)).toBeInTheDocument());
  });

  it('runs the MH-100 power-law fit on demand and shows K, n, and R-squared', async () => {
    vi.mocked(kineticsApi.mh100Fit).mockResolvedValue({
      fit: {
        K: 9.0, n: 1.99, sigma_K: 0.5, sigma_n: 0.1, r_squared: 0.998, n_points: 3,
        used_measurement_uncertainty: false, points: [], source: 'MH-100-specific empirical power-law fit',
      },
    } as any);
    renderWithMantine(<KineticsStudio initialFigure="6b" />);
    await waitFor(() => expect(screen.getByText('Growth rate vs. subcooling')).toBeInTheDocument());
    fireEvent.click(screen.getByText(/Fit v = K·ΔT\^n/));
    await waitFor(() => expect(screen.getByText(/K = 9\.000/)).toBeInTheDocument());
    expect(screen.getByText(/n = 1\.990/)).toBeInTheDocument();
    expect(kineticsApi.mh100Fit).toHaveBeenCalled();
  });

  it('shows a fit error without crashing when too few measurements exist', async () => {
    vi.mocked(kineticsApi.mh100Fit).mockRejectedValue(new Error('400 Bad Request'));
    renderWithMantine(<KineticsStudio initialFigure="6b" />);
    await waitFor(() => expect(screen.getByText('Growth rate vs. subcooling')).toBeInTheDocument());
    fireEvent.click(screen.getByText(/Fit v = K·ΔT\^n/));
    await waitFor(() => expect(screen.getByText(/400 Bad Request/)).toBeInTheDocument());
  });
});

it('opens My Run Figures on the run named in the address', async () => {
  const figures = vi.spyOn(portalApi, 'figures').mockResolvedValue({ ok: true, data: { figures: [] } } as never);
  renderWithMantine(<MemoryRouter initialEntries={['/kinetics?run=R9']}><KineticsStudioPage runKey="other" /></MemoryRouter>);
  expect(await screen.findByTestId('run-figure')).toBeInTheDocument();
  await waitFor(() => expect(figures).toHaveBeenCalledWith('R9'));
});
