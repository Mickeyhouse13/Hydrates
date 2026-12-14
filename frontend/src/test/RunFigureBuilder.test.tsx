import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { MantineProvider } from '@mantine/core';
import { RunFigureBuilder } from '../components/RunFigureBuilder';
import { portalApi } from '../utils/portalApi';

vi.mock('../utils/portalApi', () => ({ portalApi: { list: vi.fn(), figureFields: vi.fn(), figures: vi.fn(), previewFigure: vi.fn(), saveFigure: vi.fn(), reopenFigure: vi.fn(), figureDataUrl: vi.fn(() => '/x.csv'), figureBundleUrl: vi.fn(() => '/x.zip'), figureEvents: vi.fn() } }));
const fig = { ok: true, title: 'T', x_label: 'x', y_label: '°C', unit: '°C', series: [{ run: 'R1', run_id: 'R1', label: 'A', field: 'rail_temperature_c', offset_s: 0, source_mode: 'SIMULATION',
  unit: '°C', time_zero: 'run start (host clock)', t_original_s: [0, 1], t_aligned_s: [0, 1], values: [3, 4], n: 2 }] };
const saved = { id: 7, created_utc: 'x', actor: null, spec: { title: 'T', series: [{ run: 'R1', field: 'rail_temperature_c', offset_s: 0 }] }, sources: [{ run_id: 'R1', source_mode: 'SIMULATION', source_revision: 'r' }], data_sha256: 'h', n_points: 2, unit: '°C' };

describe('RunFigureBuilder', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(portalApi.list).mockResolvedValue({ ok: true, data: { runs: [{ key: 'R1', title: 'Run 1' }], total: 1 } } as never);
    vi.mocked(portalApi.figureFields).mockResolvedValue({ ok: true, data: { fields: [{ field: 'rail_temperature_c', label: 'Rail temperature', unit: '°C' }] } } as never);
    vi.mocked(portalApi.figures).mockResolvedValue({ ok: true, data: { figures: [saved] } } as never);
    vi.mocked(portalApi.figureEvents).mockResolvedValue({ ok: true, data: { runs: [], common: [] } } as never);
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

describe('My Run Figures: aligned by a named event', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(portalApi.list).mockResolvedValue({ ok: true, data: { runs: [
      { key: 'R1', title: 'Run 1', serial: 'MH100-20261211-090000Z-0001' }, { key: 'R2', title: 'Run 2', serial: 'MH100-20261211-100000Z-0002' }], total: 2 } } as never);
    vi.mocked(portalApi.figureFields).mockResolvedValue({ ok: true, data: { fields: [{ field: 'te_control_temp_c', label: 'Copper cold-block temperature', unit: '°C', lab_controller: true }] } } as never);
    vi.mocked(portalApi.figures).mockResolvedValue({ ok: true, data: { figures: [] } } as never);
    vi.mocked(portalApi.previewFigure).mockResolvedValue({ ok: true, data: { figure: fig } } as never);
    const ev = (name: string, utc: string) => ({ name, t: 0, utc, source: 'test' });
    vi.mocked(portalApi.figureEvents).mockImplementation(async (keys: string[]) => ({ ok: true, data: {
      runs: keys.map((k) => ({ run: k, run_serial: k === 'R1' ? 'MH100-20261211-090000Z-0001' : 'MH100-20261211-100000Z-0002', found: true,
        events: k === 'R1' ? [ev('run start', '2026-12-11T09:00:00Z'), ev('stability zone entry', '2026-12-11T09:20:00Z'), ev('reviewed onset', '2026-12-11T09:40:00Z')]
          : [ev('run start', '2026-12-11T10:00:00Z'), ev('stability zone entry', '2026-12-11T10:05:00Z')] })),
      common: keys.length > 1 ? ['run start', 'stability zone entry'] : ['run start', 'stability zone entry', 'reviewed onset'] } }) as never);
  });

  it('offers only events every chosen run has, shows each run’s own event time, and sends the event in the recipe', async () => {
    render(<MantineProvider><RunFigureBuilder runKey={null} /></MantineProvider>);
    await waitFor(() => expect((screen.getByTestId('rf-run-0') as HTMLSelectElement).options.length).toBe(3));
    expect(screen.getByTestId('rf-run-0')).toHaveTextContent('MH100-20261211-090000Z-0001 · Run 1');      // runs by serial
    fireEvent.change(screen.getByTestId('rf-run-0'), { target: { value: 'R1' } });
    fireEvent.change(screen.getByTestId('rf-field-0'), { target: { value: 'te_control_temp_c' } });
    fireEvent.click(screen.getByText('Add series'));
    fireEvent.change(screen.getByTestId('rf-run-1'), { target: { value: 'R2' } });
    fireEvent.change(screen.getByTestId('rf-field-1'), { target: { value: 'te_control_temp_c' } });
    await waitFor(() => expect(portalApi.figureEvents).toHaveBeenLastCalledWith(['R1', 'R2']));
    const align = screen.getByTestId('rf-align') as HTMLSelectElement;
    await waitFor(() => expect([...align.options].map((o) => o.value)).toContain('stability zone entry'));
    const onset = [...align.options].find((o) => o.value === 'reviewed onset')!;
    expect(onset.disabled).toBe(true);                                                  // R2 has no reviewed onset
    expect(onset.textContent).toContain('not in every run');
    fireEvent.change(align, { target: { value: 'stability zone entry' } });
    expect(screen.getByTestId('rf-event-times')).toHaveTextContent('MH100-20261211-090000Z-0001: stability zone entry at 2026-12-11 09:20:00 UTC');
    expect(screen.getByTestId('rf-event-times')).toHaveTextContent('MH100-20261211-100000Z-0002: stability zone entry at 2026-12-11 10:05:00 UTC');
    fireEvent.click(screen.getByTestId('rf-preview'));
    await waitFor(() => expect(portalApi.previewFigure).toHaveBeenCalled());
    const [anchor, sent] = vi.mocked(portalApi.previewFigure).mock.calls[0];
    expect(anchor).toBe('R1');                                                          // no open run: the first series' run
    expect(sent.align_event).toBe('stability zone entry');
    expect(sent.series.map((s) => s.run)).toEqual(['R1', 'R2']);
    expect(screen.getByTestId('rf-save')).toHaveTextContent('Save recipe with MH100-20261211-090000Z-0001');
  });

  it('offers the figure, its data and its recipe as one download for a saved figure', async () => {
    vi.mocked(portalApi.figures).mockResolvedValue({ ok: true, data: { figures: [{ ...saved, spec: { ...saved.spec, align_event: 'run start' } }] } } as never);
    render(<MantineProvider><RunFigureBuilder runKey="R1" /></MantineProvider>);
    await waitFor(() => screen.getByTestId('rf-bundle'));
    expect(screen.getByTestId('rf-saved')).toHaveTextContent('aligned on run start');
    expect(screen.getByTestId('rf-bundle')).toHaveAttribute('href', '/x.zip');
  });

  it('keeps the chosen time range in the recipe, refuses one that runs backwards, and shows the review and fit behind the figure', async () => {
    vi.mocked(portalApi.figureFields).mockResolvedValue({ ok: true, data: { fields: [{ field: 'front_position_um', label: 'Hydrate front position', unit: 'µm', analysis: true }] } } as never);
    const fit = { analysis_id: 5, interval: { t_from_s: 0, t_to_s: 8 }, window_on_figure_s: [-4, 4], n_points: 5, method: 'm', v_um_s: 50, sigma_total_um_s: 1, frames: [] };
    vi.mocked(portalApi.previewFigure).mockResolvedValue({ ok: true, data: { figure: { ...fig, series: [{ ...fig.series[0], fit }] }, provenance: { filters: {}, versions: { eligibility_rule: 'eligibility-2', run_review_rule: 2 },
      runs: [{ run_id: 'R1', run_serial: 'S1', reviews: [{ outcome: 'hydrate onset', reviewed: true, verdict: 'onset_confirmed', revision: 2, evidence: [{}] }], front_fits: [fit], eligibility: { rule_version: 'eligibility-2', results: { front_propagation_rate: { status: 'eligible', codes: [] } } } }] } } } as never);
    render(<MantineProvider><RunFigureBuilder runKey="R1" /></MantineProvider>);
    await waitFor(() => expect((screen.getByTestId('rf-field-0') as HTMLSelectElement).options.length).toBe(2));
    fireEvent.change(screen.getByTestId('rf-field-0'), { target: { value: 'front_position_um' } });
    fireEvent.change(screen.getByTestId('rf-from-0'), { target: { value: '8' } });
    fireEvent.change(screen.getByTestId('rf-to-0'), { target: { value: '2' } });
    expect((screen.getByTestId('rf-preview') as HTMLButtonElement).disabled).toBe(true);
    fireEvent.change(screen.getByTestId('rf-from-0'), { target: { value: '-4' } });
    fireEvent.click(screen.getByTestId('rf-preview'));
    const p = await waitFor(() => screen.getByTestId('rf-provenance'));
    expect(vi.mocked(portalApi.previewFigure).mock.calls[0][1].series[0]).toMatchObject({ t_from_s: -4, t_to_s: 2 });
    expect(p).toHaveTextContent('onset confirmed (review revision 2, 1 evidence links)');
    expect(p).toHaveTextContent('front fit #5: 50.00 ± 1.00 µm/s over -4.0 to 4.0 s on this axis, 5 points, eligible');
    expect(document.querySelectorAll('circle').length).toBe(2);                              // measured frames: points, no line between them
  });

  it('says what changed under a reopened figure', async () => {
    vi.mocked(portalApi.figures).mockResolvedValue({ ok: true, data: { figures: [saved] } } as never);
    vi.mocked(portalApi.reopenFigure).mockResolvedValue({ ok: true, data: { figure: saved, rendered: fig, matches_saved: false, provenance_recorded: true, changes: ['S1: the review of “hydrate onset” was revision 1 (onset confirmed), now revision 2 (inconclusive)'] } } as never);
    render(<MantineProvider><RunFigureBuilder runKey="R1" /></MantineProvider>);
    fireEvent.click(await waitFor(() => screen.getByText('Reopen')));
    await waitFor(() => expect(screen.getByTestId('rf-changes')).toHaveTextContent('now revision 2'));
  });
});
