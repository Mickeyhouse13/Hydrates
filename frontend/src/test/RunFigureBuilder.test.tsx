import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { MantineProvider } from '@mantine/core';
import { RunFigureBuilder } from '../components/RunFigureBuilder';
import { portalApi } from '../utils/portalApi';

vi.mock('../utils/portalApi', () => ({ portalApi: { list: vi.fn(), figureFields: vi.fn(), figures: vi.fn(), previewFigure: vi.fn(), saveFigure: vi.fn(), reopenFigure: vi.fn(), figureDataUrl: vi.fn(() => '/x.csv') } }));
const fig = { ok: true, title: 'T', x_label: 'x', y_label: '°C', unit: '°C', series: [{ run: 'R1', run_id: 'R1', label: 'A', field: 'rail_temperature_c', offset_s: 0, source_mode: 'SIMULATION',
  unit: '°C', time_zero: 'run start (host clock)', t_original_s: [0, 1], t_aligned_s: [0, 1], values: [3, 4], n: 2 }] };
const saved = { id: 7, created_utc: 'x', actor: null, spec: { title: 'T', series: [{ run: 'R1', field: 'rail_temperature_c', offset_s: 0 }] }, sources: [{ run_id: 'R1', source_mode: 'SIMULATION', source_revision: 'r' }], data_sha256: 'h', n_points: 2, unit: '°C' };

describe('RunFigureBuilder', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(portalApi.list).mockResolvedValue({ ok: true, data: { runs: [{ key: 'R1', title: 'Run 1' }], total: 1 } } as never);
    vi.mocked(portalApi.figureFields).mockResolvedValue({ ok: true, data: { fields: [{ field: 'rail_temperature_c', label: 'Rail temperature', unit: '°C' }] } } as never);
    vi.mocked(portalApi.figures).mockResolvedValue({ ok: true, data: { figures: [saved] } } as never);
  });
  it('lists saved figures and says whether a reopened figure still matches its saved data', async () => {
    vi.mocked(portalApi.reopenFigure).mockResolvedValue({ ok: true, data: { figure: saved, rendered: fig, matches_saved: true } } as never);
    render(<MantineProvider><RunFigureBuilder runKey="R1" /></MantineProvider>);
    await waitFor(() => screen.getByTestId('rf-saved'));
    fireEvent.click(screen.getByText('Reopen'));
    const m = await waitFor(() => screen.getByTestId('rf-match'));
    expect(m.textContent).toContain('data matches what was saved');
  });
  it('cannot preview or save until every series states its run, channel and offset', async () => {
    render(<MantineProvider><RunFigureBuilder runKey="R1" /></MantineProvider>);
    await waitFor(() => screen.getByTestId('rf-preview'));
    expect((screen.getByTestId('rf-preview') as HTMLButtonElement).disabled).toBe(true);
    expect((screen.getByTestId('rf-save') as HTMLButtonElement).disabled).toBe(true);
    expect(portalApi.saveFigure).not.toHaveBeenCalled();
  });
});
