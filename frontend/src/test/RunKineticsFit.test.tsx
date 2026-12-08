import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { MantineProvider } from '@mantine/core';
import { RunKineticsFit } from '../components/RunKineticsFit';
import { portalApi } from '../utils/portalApi';

vi.mock('../utils/portalApi', () => ({ portalApi: { frontCompare: vi.fn(), kineticsFits: vi.fn(), computeKineticsFit: vi.fn(), saveKineticsFit: vi.fn() } }));
const row = (id: number, sub: number) => ({ plotted: true, analysis_id: id, run_id: `R${id}`, source_label: 'Simulation', rate_um_s: 1 / id, subcooling_k: sub, pressure_mean_bar: 60 });
const fit = { model: 'v = K * dT^n', label: 'empirical fit to MH-100 measurements, not a mechanistic model', pressure_range_bar: [60, 60],
  result: { K: 2, n: 1.1, sigma_K: 0.1, sigma_n: 0.05, r_squared: 0.99, n_points: 3 }, inputs: [{ analysis_id: 1, residual_um_s: 0.01 }] };

describe('RunKineticsFit', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(portalApi.frontCompare).mockResolvedValue({ ok: true, data: { rows: [row(1, 3), row(2, 4), row(3, 5)] } } as never);
    vi.mocked(portalApi.kineticsFits).mockResolvedValue({ ok: true, data: { fits: [] } } as never);
  });
  it('needs three picked analyses and a run to fit or save', async () => {
    render(<MantineProvider><RunKineticsFit runKey="R3" /></MantineProvider>);
    await waitFor(() => screen.getByTestId('kfit-pick-1'));
    expect((screen.getByTestId('kfit-compute') as HTMLButtonElement).disabled).toBe(true);
    expect((screen.getByTestId('kfit-save') as HTMLButtonElement).disabled).toBe(true);
  });
  it('previews parameters with uncertainty and saves only on request', async () => {
    vi.mocked(portalApi.computeKineticsFit).mockResolvedValue({ ok: true, data: { fit } } as never);
    vi.mocked(portalApi.saveKineticsFit).mockResolvedValue({ ok: true, data: { fit, duplicate: false } } as never);
    render(<MantineProvider><RunKineticsFit runKey="R3" /></MantineProvider>);
    await waitFor(() => screen.getByTestId('kfit-pick-1'));
    [1, 2, 3].forEach((i) => fireEvent.click(screen.getByTestId(`kfit-pick-${i}`)));
    fireEvent.click(screen.getByTestId('kfit-compute'));
    const res = await waitFor(() => screen.getByTestId('kfit-result'));
    expect(res.textContent).toContain('K = 2 ± 0.1');
    expect(portalApi.saveKineticsFit).not.toHaveBeenCalled();
    fireEvent.click(screen.getByTestId('kfit-save'));
    await waitFor(() => expect(portalApi.saveKineticsFit).toHaveBeenCalledWith('R3', expect.objectContaining({ analysis_ids: [1, 2, 3], subcooling_basis: 'rail' })));
  });
});
