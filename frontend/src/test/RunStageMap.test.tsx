import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { MemoryRouter, Routes, Route } from 'react-router-dom';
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

describe('RunStageMap on the run’s measured stage revision', () => {
  const GEO = { available: true, source: 'stored with the run when it was created', axis: 'position along the capillary', axis_reference: 'upstream edge of the cooled block', note: 'design positions',
    features: [
      { id: 'cooled_length', label: 'Cooled length', kind: 'cooled_length', file: 'cold.stl', file_sha256: 'a', origin: 'revision CAD', from_mm: 0, to_mm: 40, length_mm: 40 },
      { id: 'capillary', label: 'Capillary', kind: 'capillary', file: 'cap.stl', file_sha256: 'b', origin: 'revision CAD', from_mm: -30, to_mm: 70, length_mm: 100 },
      { id: 'block_probe', label: 'Block probe', kind: 'temperature_probe', file: 'mp.stl', file_sha256: 'c', origin: 'revision CAD', at_mm: 20, extent_mm: 0.9 }] };
  const mapWith = (geometry: unknown, locations: unknown[]) => vi.mocked(portalApi.reactorMap).mockResolvedValue({ ok: true, data: { run_id: 'R', run_serial: 'MH100-20261211-090000Z-0001',
    coordinates: 'One axis', axis_reference: 'upstream edge of the cooled block', stage_revision: { id: 'revb-abc', label: 'Rev B', status: 'PLANNING_ONLY', n_files: 9 }, geometry, locations } } as never);
  const at = (id: number, kind: string, x: number, on: boolean, open_link: string | null = null) => ({ id, superseded: false, kind, label: `${kind} ${id}`, x_mm: x, on_axis: on,
    reference: on ? 'upstream edge of the cooled block' : 'tape mark', evidence_id: open_link ? 'e' : null, open_link, width_mm: kind === 'viewing_window' ? 2 : null });
  beforeEach(() => { vi.clearAllMocks(); vi.mocked(portalApi.evidence).mockResolvedValue({ ok: true, data: { evidence: [] } } as never); });

  it('draws the cooled length, capillary and probe from the revision, and only the run locations measured on that axis', async () => {
    mapWith(GEO, [at(1, 'viewing_window', 18, true), at(2, 'raman_spot', 19, true), at(3, 'sensor', 5, false)]);
    wrap(<RunStageMap runKey="R" />);
    await waitFor(() => screen.getByTestId('run-map-svg'));
    expect(screen.getByTestId('run-map-revision')).toHaveTextContent('geometry stored with the run');
    for (const id of ['cooled_length', 'capillary', 'block_probe']) expect(screen.getByTestId(`run-map-part-${id}`)).toBeTruthy();
    expect(screen.getByText('cooled length 40 mm')).toBeTruthy();
    expect(screen.getByTestId('run-map-mark-viewing_window')).toBeTruthy();
    expect(screen.getByTestId('run-map-mark-raman_spot')).toBeTruthy();
    expect(screen.queryByTestId('run-map-mark-sensor')).toBeNull();                       // measured from a tape mark: listed, not drawn
    expect(screen.getAllByTestId('run-map-location')[2]).toHaveTextContent('not drawn: measured from another reference');
    expect(screen.getByTestId('loc-on-axis')).toBeTruthy();
    expect(screen.queryByTestId('loc-ref')).toBeNull();                                  // new entries use the axis datum by default
  });

  it('opens the linked evidence when its marker is clicked, and selects an unlinked one', async () => {
    mapWith(GEO, [at(1, 'raman_spot', 19, true, '/experiments/R?tab=evidence&item=e'), at(2, 'viewing_window', 18, true)]);
    render(<MantineProvider><MemoryRouter initialEntries={['/reactor-map']}><Routes>
      <Route path="/reactor-map" element={<RunStageMap runKey="R" />} />
      <Route path="/experiments/R" element={<div data-testid="evidence-page" />} /></Routes></MemoryRouter></MantineProvider>);
    await waitFor(() => screen.getByTestId('run-map-mark-viewing_window'));
    fireEvent.click(screen.getByTestId('run-map-mark-viewing_window'));
    expect(screen.getAllByTestId('run-map-location')[1].style.fontWeight).toBe('700');
    fireEvent.click(screen.getByTestId('run-map-mark-raman_spot'));
    await waitFor(() => screen.getByTestId('evidence-page'));
  });

  it('draws no geometry when the run’s revision is no longer on disk and was not stored', async () => {
    mapWith({ available: false, features: [], reason: 'The stage files have changed since this run' }, [at(1, 'raman_spot', 3, true)]);
    wrap(<RunStageMap runKey="R" />);
    await waitFor(() => screen.getByTestId('run-map-no-geometry'));
    expect(screen.queryByTestId('run-map-svg')).toBeNull();
    expect(screen.getByTestId('run-map-location')).toBeTruthy();
  });

  it('draws marks at their known position, lists the rest as unknown, and zooms to the field of view', async () => {
    const obs = (id: string, kind: string, x: number | null, reason: string | null = null) => ({ id, kind, label: kind === 'spectrum' ? 'Raman spectrum' : 'Hydrate front mark', evidence_id: id, open_link: `/experiments/R?item=${id}`, acquired_utc: null, x_mm: x, uncertainty_mm: null, basis: 'field of view “10x”', reason });
    vi.mocked(portalApi.reactorMap).mockResolvedValue({ ok: true, data: { run_id: 'R', coordinates: 'c', stage_revision: { id: 'r', label: 'B', status: 's', n_files: 1 }, geometry: GEO,
      locations: [at(1, 'viewing_window', 18, true)], observations: [obs('a', 'front_position', 17.8), obs('b', 'spectrum', null, 'no Raman spot entry names this spectrum'), obs('c', 'spectrum', null, 'no Raman spot entry names this spectrum')],
      unknown: [{ what: 'Raman acquisition spot', reason: 'not entered for this run' }] } } as never);
    wrap(<RunStageMap runKey="R" />);
    await waitFor(() => screen.getByTestId('run-map-obs-front_position'));
    expect(screen.queryByTestId('run-map-obs-spectrum')).toBeNull();
    expect(screen.getByTestId('run-map-observations')).toHaveTextContent('17.8 mm (uncertainty not stated)');
    const unknown = screen.getByTestId('run-map-unknown');
    expect(unknown).toHaveTextContent('Raman acquisition spot: unknown, not entered for this run');
    expect(unknown).toHaveTextContent('Raman spectrum (2): unknown, no Raman spot entry names this spectrum');
    const x = () => screen.getByTestId('run-map-obs-front_position').getAttribute('d');
    const before = x();
    fireEvent.click(screen.getByText('Field of view'));
    expect(x()).not.toBe(before);
  });

  it('corrects an entry by superseding it, with the image direction', async () => {
    mapWith(GEO, [at(7, 'viewing_window', 18, true)]);
    vi.mocked(portalApi.addLocation).mockResolvedValue({ ok: true, data: {} } as never);
    wrap(<RunStageMap runKey="R" />);
    fireEvent.click(await waitFor(() => screen.getByTestId('loc-correct')));
    fireEvent.change(screen.getByTestId('loc-direction'), { target: { value: 'with_flow' } });
    fireEvent.click(screen.getByTestId('loc-save'));
    await waitFor(() => expect(portalApi.addLocation).toHaveBeenCalled());
    expect(vi.mocked(portalApi.addLocation).mock.calls[0][1]).toMatchObject({ supersedes: 7, kind: 'viewing_window', x_mm: 18, image_direction: 'with_flow', on_stage_axis: true });
  });
});
