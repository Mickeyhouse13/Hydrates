/** Raman & Microscope: old links land on the right section, the workstation view has no standalone camera,
 *  LabSpec 6 shows as not connected, and an import shows the run it will be saved to before anything is saved. */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { fireEvent, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { renderWithMantine } from './helpers';

const view = vi.hoisted(() => ({ embedded: true }));
vi.mock('../utils/embedded', () => ({ get embedded() { return view.embedded; } }));
// the live pages poll their own endpoints; stand-ins keep these tests on the workspace itself
vi.mock('../pages/Raman', () => ({ Raman: () => <div data-testid="latest-spectrum-stub" /> }));
vi.mock('../pages/LiveImaging', () => ({ LiveImaging: () => <div data-testid="camera-preview-stub" /> }));

import { LegacyRedirect, RamanMicroscope } from '../pages/RamanMicroscope';

const RUN = { key: 'r42', run_id: 'r42', experiment_id: 'e42', title: 'Capillary CO2 at 300 psi', date_utc: '2026-12-08T10:00:00Z', protocol: null,
  source_mode: 'LAB_CONTROLLER', source_revision: 1, source_label: 'Lab Controller', status: 'running', legacy: false, evidence: { images: 0, raman: 0 }, needs_review: false };

function stubApi() {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const u = String(url);
    const body = u.includes('/evidence/formats') ? { raman: { layout: 'two columns', delimiters: ['tab'], decimal: '.', optional_header_lines: 'yes', optional_column_names: 'yes',
        x_headers: [], x_units: ['cm-1'], min_points: 10, max_points: 100000, max_bytes: 5242880, encodings: ['UTF-8'] } }
      : u.includes('/evidence') ? { evidence: [] }
      : u.includes('/telemetry') ? { available: false, time_basis: { kind: 'elapsed' } }
      : u.includes('/api/portal/runs') ? { runs: [RUN], total: 1 }
      : {};
    return { ok: true, status: 200, json: async () => body } as Response;
  }));
}

function Where() {
  const l = useLocation();
  return <div data-testid="where">{l.pathname}{l.search}</div>;
}

function renderAt(path: string) {
  return renderWithMantine(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/raman-microscope" element={<><RamanMicroscope mode="LIVE" /><Where /></>} />
        <Route path="/imaging" element={<LegacyRedirect section="microscope" />} />
        <Route path="/raman" element={<LegacyRedirect section="raman" />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe('Raman & Microscope', () => {
  beforeEach(() => { view.embedded = true; stubApi(); });
  afterEach(() => { vi.unstubAllGlobals(); });

  it('routes an old Live Imaging link to the microscope section, keeping its run and frame', async () => {
    renderAt('/imaging?run=r42&item=images%2Fa.png');
    await waitFor(() => expect(screen.getByTestId('raman-microscope')).toHaveAttribute('data-section', 'microscope'));
    const where = new URL(screen.getByTestId('where').textContent!, 'http://x');
    expect(where.pathname).toBe('/raman-microscope');
    expect(where.searchParams.get('run')).toBe('r42');
    expect(where.searchParams.get('item')).toBe('images/a.png');
  });

  it('routes an old Raman link to the Raman section', async () => {
    renderAt('/raman?run=r42');
    await waitFor(() => expect(screen.getByTestId('raman-microscope')).toHaveAttribute('data-section', 'raman'));
    expect(screen.getByTestId('run-raman-evidence')).toBeInTheDocument();
  });

  it('shows LabSpec 6 as not connected', () => {
    renderAt('/raman-microscope');
    expect(screen.getByTestId('labspec-state')).toHaveTextContent('Not connected');
  });

  it('leaves the standalone camera out of the workstation view', async () => {
    renderAt('/raman-microscope?section=microscope&run=r42');
    await waitFor(() => expect(screen.getByTestId('frame-import-open')).toBeInTheDocument());
    expect(screen.queryByTestId('camera-preview-stub')).toBeNull();
    expect(screen.queryByTestId('frame-save-preview')).toBeNull();
    expect(screen.getByTestId('rm-no-camera')).toBeInTheDocument();
    fireEvent.click(screen.getByTestId('rm-section').querySelector('input[value="raman"]')!);
    await waitFor(() => expect(screen.getByTestId('raman-microscope')).toHaveAttribute('data-section', 'raman'));
    expect(screen.queryByTestId('latest-spectrum-stub')).toBeNull();
  });

  it('keeps the camera preview in the browser dashboard', async () => {
    view.embedded = false;
    renderAt('/raman-microscope?section=microscope&run=r42');
    expect(screen.getByTestId('camera-preview-stub')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByTestId('frame-save-preview')).toBeInTheDocument());
  });

  it('shows the selected run in the spectrum import before anything is saved', async () => {
    renderAt('/raman-microscope?section=raman&run=r42');
    await waitFor(() => expect(screen.getByTestId('evidence-run-select')).toHaveValue('r42'));
    fireEvent.click(screen.getByTestId('raman-import-open'));
    const target = await screen.findByTestId('import-target');
    expect(target).toHaveAttribute('data-run', 'r42');
    expect(screen.getByTestId('import-target-title')).toHaveTextContent('Capillary CO2 at 300 psi');
    expect(screen.getByTestId('import-target-id')).toHaveTextContent('r42');
    expect(screen.queryByTestId('raman-import-submit')).toBeNull();   // no file chosen yet, so nothing can be saved
  });

  it('shows the selected run in the frame import too', async () => {
    renderAt('/raman-microscope?section=microscope&run=r42');
    await waitFor(() => expect(screen.getByTestId('evidence-run-select')).toHaveValue('r42'));
    fireEvent.click(screen.getByTestId('frame-import-open'));
    expect(await screen.findByTestId('import-target-title')).toHaveTextContent('Capillary CO2 at 300 psi');
  });
});
