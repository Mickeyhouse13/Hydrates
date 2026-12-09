/** Depth-scan heatmap: a scan as position against Raman shift, band windows, per-point times, and its camera image. */
import { describe, it, expect, vi, afterEach } from 'vitest';
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { renderWithMantine } from './helpers';
import { DepthScanHeatmap, type Scan } from '../components/evidence/DepthScanHeatmap';
import { colourAt } from '../components/evidence/heatmapColour';

const scan = (over: Partial<Scan> = {}): Scan => ({
  scan_id: 's1', name: 'Z scan_01.l6m', format: 'LS6', axis: 'Z', position_unit: 'um', count: 3, complete: true,
  positions: [-20, -10, 0], evidence_ids: ['raman/a-001.csv', 'raman/a-002.csv', 'raman/a-003.csv'],
  acquired_utc: ['2026-12-09T10:00:00Z', '2026-12-09T10:00:20Z', '2026-12-09T10:00:40Z'], time_per_point: true,
  image: 'images/cam.png', x: [1000, 1001, 1002, 1003], z: [[1, 2, 3, 4], [2, 3, 4, 5], [9, 8, 7, 6]], z_min: 1, z_max: 9, ...over,
});

function stub(scans: Scan[]) {
  const urls: string[] = [];
  vi.stubGlobal('fetch', vi.fn(async (u: string) => { urls.push(String(u)); return { ok: true, status: 200, json: async () => ({ scans }) } as Response; }));
  return urls;
}
const at = (path: string) => renderWithMantine(<MemoryRouter initialEntries={[path]}><DepthScanHeatmap /></MemoryRouter>);

describe('Depth-scan heatmap', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('draws the scan as one matrix with its unit, own times and image', async () => {
    const urls = stub([scan()]);
    at('/raman-microscope?run=r1');
    const map = await screen.findByTestId('scan-heatmap');
    expect(map).toHaveAttribute('data-rows', '3');
    expect(map).toHaveAttribute('data-cols', '4');
    expect(urls[0]).toContain('/api/raman-peaks/runs/r1/scans');
    expect(screen.getByTestId('depth-scan')).toHaveTextContent('Z (µm)');
    expect(screen.getByTestId('scan-timing')).toHaveTextContent('Each point has its own time');
    expect(screen.getByTestId('scan-image').querySelector('img')?.getAttribute('src')).toContain(encodeURIComponent('images/cam.png'));    expect(screen.queryByTestId('scan-binned')).toBeNull();
  });

  it('says when columns average several points of a long spectrum', async () => {
    stub([scan({ binned: { native_points: 10912, columns: 1500 } })]);
    at('/raman-microscope?run=r1');
    expect(await screen.findByTestId('scan-binned')).toHaveTextContent('Each column averages about 7 of the spectrum’s 10912 points');
  });

  it('asks the server for a band window', async () => {
    const urls = stub([scan()]);
    at('/raman-microscope?run=r1');
    await screen.findByTestId('scan-heatmap');
    fireEvent.click(within(screen.getByTestId('scan-band')).getByText('O–H 2900–3800'));
    await waitFor(() => expect(urls.some((u) => u.includes('lo=2900&hi=3800'))).toBe(true));
  });

  it('says when a TXT scan has no time per point', async () => {
    stub([scan({ format: 'TXT', position_unit: null, time_per_point: false, image: null })]);
    at('/raman-microscope?run=r1');
    expect(await screen.findByTestId('scan-timing')).toHaveTextContent('saved as TXT');
    expect(screen.getByTestId('depth-scan')).toHaveTextContent('unit not stated');
    expect(screen.queryByTestId('scan-image')).toBeNull();
  });

  it('shows nothing for a run without scans or without a run', async () => {
    stub([]);
    const { container } = at('/raman-microscope?run=r1');
    await waitFor(() => expect(container.querySelector('[data-testid="depth-scan"]')).toBeNull());
    at('/raman-microscope');
    expect(screen.queryByTestId('depth-scan')).toBeNull();
  });

  it('colour scale runs light to dark in one hue', () => {
    const lum = (c: number[]) => 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
    const steps = [0, 0.25, 0.5, 0.75, 1].map((f) => lum(colourAt(f)));
    expect(steps.every((v, i) => i === 0 || v < steps[i - 1])).toBe(true);
  });
});
