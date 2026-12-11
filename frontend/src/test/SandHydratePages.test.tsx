import { describe, it, expect } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import { FormationKinetics } from '../pages/FormationKinetics';
import { ReactorMap } from '../pages/ReactorMap';
import { renderWithMantine } from './helpers';
import { MemoryRouter } from 'react-router-dom';

describe('FormationKinetics', () => {
  it('renders charts, labels output as simulated and states the model limits', () => {
    renderWithMantine(<MemoryRouter><FormationKinetics /></MemoryRouter>);
    expect(screen.getByText('Formation Kinetics')).toBeInTheDocument();
    expect(screen.getByTestId('reference-models')).toHaveTextContent(/Reference Models.*SIMULATED/);
    expect(screen.getByText(/not a prediction for MH-100/i)).toBeInTheDocument();
    expect(screen.getAllByRole('img').length).toBeGreaterThanOrEqual(3);
    expect(screen.getByText(/CH4 mass-balance check/)).toBeInTheDocument();
  });
});

describe('ReactorMap', () => {
  it('runs the 2-D simulation and shows the hydrate saturation range', async () => {
    renderWithMantine(<MemoryRouter><ReactorMap /></MemoryRouter>);
    expect(screen.getByText('Reactor Map')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText(/Final hydrate saturation range/)).toBeInTheDocument(), { timeout: 20000 });
    expect(screen.getByText(/0\.49 next to the cooling fluid/)).toBeInTheDocument();
  }, 30000);
});
