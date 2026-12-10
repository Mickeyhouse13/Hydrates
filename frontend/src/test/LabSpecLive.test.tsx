/** LabSpec 6 live panel: folder setting, connection state, the newest auto-saved spectrum, and where it was saved. */
import { describe, it, expect, vi, afterEach } from 'vitest';
import { cleanup, fireEvent, screen, waitFor } from '@testing-library/react';
import { renderWithMantine } from './helpers';
import { LabSpecLive, type LabSpecStatus } from '../components/evidence/LabSpecLive';

const base: LabSpecStatus = {
  state: 'not_configured', folder: null, enabled: false, units_cm1_confirmed: false, watching_since_utc: null, last_scan_utc: null,
  scan_error: null, latest: null, events: [], saving_to: null,
};
const latest = {
  id: 1, name: 'water_01.txt', file: 'C:\\LabSpec Data\\P\\S\\water_01.txt', file_written_utc: '2026-12-09T10:00:00Z', layout: 'array' as const,
  n_spectra: 3, n_points: 5, position: -160, saved: { run_id: 'r42', run_name: 'CO2 at 300 psi', evidence_ids: ['raman/a-001.csv'] },
};

function stub(status: LabSpecStatus, onPost?: (body: unknown) => { status: number; body: unknown }) {
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const u = String(url);
    if (u.includes('/api/labspec/config') && onPost) {
      const r = onPost(JSON.parse(String(init?.body)));
      return { ok: r.status < 400, status: r.status, json: async () => r.body } as Response;
    }
    const body = u.includes('/api/labspec/latest') ? { latest: { ...latest, x: [100, 200, 300, 400, 500], y: [1, 5, 2, 9, 1] } }
      : u.includes('/api/labspec/detect') ? { detected: { folder: 'C:\\Users\\Other\\Their data' } } : status;
    return { ok: true, status: 200, json: async () => body } as Response;
  }));
}

describe('LabSpec 6 live panel', () => {
  afterEach(() => { vi.unstubAllGlobals(); });

  it('asks for the auto-save folder while not connected, and shows the server reason when it is refused', async () => {
    let sent: unknown = null;
    stub(base, (b) => { sent = b; return { status: 422, body: { error: 'C:\\nope is not an existing folder on this computer.' } }; });
    renderWithMantine(<LabSpecLive />);
    await waitFor(() => expect(screen.getByTestId('labspec-settings')).toBeInTheDocument());
    expect(screen.getByTestId('labspec-state')).toHaveTextContent('Not connected');
    fireEvent.change(screen.getByTestId('labspec-folder'), { target: { value: 'C:\\nope' } });
    fireEvent.click(screen.getByTestId('labspec-units'));
    fireEvent.click(screen.getByTestId('labspec-save'));
    expect(await screen.findByTestId('labspec-settings-error')).toHaveTextContent('not an existing folder');
    expect(sent).toEqual({ folder: 'C:\\nope', units_cm1_confirmed: true, enabled: true });
  });

  it("offers LabSpec's last folder as a suggestion only; the field stays empty until the operator picks it", async () => {
    stub(base);
    renderWithMantine(<LabSpecLive />);
    expect(await screen.findByTestId('labspec-detected')).toHaveTextContent('check it is yours');
    expect(screen.getByTestId('labspec-folder')).toHaveValue('');
    fireEvent.click(screen.getByTestId('labspec-use-detected'));
    expect(screen.getByTestId('labspec-folder')).toHaveValue('C:\\Users\\Other\\Their data');
  });

  it('shows the newest spectrum, where it was saved, and tells the page to refresh its saved spectra', async () => {
    stub({ ...base, state: 'watching', folder: 'C:\\LabSpec Data', enabled: true, units_cm1_confirmed: true, latest,
      saving_to: { run_id: 'r42', name: 'CO2 at 300 psi', status: 'running' } });
    const onNewSaved = vi.fn();
    renderWithMantine(<LabSpecLive onNewSaved={onNewSaved} />);
    await waitFor(() => expect(screen.getByTestId('labspec-latest')).toBeInTheDocument());
    expect(screen.getByTestId('labspec-state')).toHaveAttribute('data-state', 'watching');
    expect(screen.getByTestId('labspec-target')).toHaveTextContent('saved to run CO2 at 300 psi');
    expect(screen.getByTestId('labspec-latest-saved')).toHaveTextContent('Saved to CO2 at 300 psi');
    expect(screen.getByTestId('labspec-latest-facts')).toHaveTextContent('scan of 3 spectra');
    expect(screen.getByTestId('raman-plot')).toHaveAttribute('data-points', '5');
    expect(onNewSaved).toHaveBeenCalledTimes(1);
    expect(screen.queryByTestId('labspec-settings')).toBeNull();
  });

  it('sums up the watcher, the latest file and the destination run: attached, still being written, not attached', async () => {
    const watching = { ...base, state: 'watching' as const, folder: 'C:\\LabSpec Data', enabled: true, units_cm1_confirmed: true, last_scan_utc: '2026-12-09T10:00:05Z' };
    const received = { kind: 'image' as const, id: 7, name: 'site_03.jpg', file_written_utc: '2026-12-09T10:00:00Z', detected_utc: '2026-12-09T10:00:02Z' };
    stub({ ...watching, saving_to: { run_id: 'r42', name: 'CO2 at 300 psi', status: 'running' },
      latest_received: { ...received, attached_to: { run_id: 'r42', run_name: 'CO2 at 300 psi' }, not_saved_reason: null }, pending_files: [] });
    renderWithMantine(<LabSpecLive />);
    const latestCell = await screen.findByTestId('labspec-summary-latest');
    expect(screen.getByTestId('labspec-summary-watcher')).toHaveTextContent('Connected: watching the auto-save folder');
    expect(latestCell).toHaveAttribute('data-state', 'attached');
    expect(latestCell).toHaveTextContent('site_03.jpg (camera image)');
    expect(screen.getByTestId('labspec-summary-attachment')).toHaveTextContent('Attached to run CO2 at 300 psi');
    expect(screen.getByTestId('labspec-target')).toHaveTextContent('CO2 at 300 psi');
    cleanup(); vi.unstubAllGlobals();

    stub({ ...watching, saving_to: { run_id: 'r42', name: 'CO2 at 300 psi', status: 'running' },
      latest_received: { ...received, attached_to: { run_id: 'r42', run_name: 'CO2 at 300 psi' }, not_saved_reason: null },
      pending_files: [{ name: 'depth_09.l6m', file_written_utc: '2026-12-09T10:00:06Z' }] });
    renderWithMantine(<LabSpecLive />);
    await waitFor(() => expect(screen.getByTestId('labspec-summary-latest')).toHaveAttribute('data-state', 'pending'));
    expect(screen.getByTestId('labspec-summary-attachment')).toHaveTextContent('Pending: depth_09.l6m still being written by LabSpec');
    cleanup(); vi.unstubAllGlobals();

    stub({ ...watching, latest_received: { ...received, kind: 'spectrum', name: 'w.txt', attached_to: null, not_saved_reason: 'no_run' }, pending_files: [] });
    renderWithMantine(<LabSpecLive />);
    await waitFor(() => expect(screen.getByTestId('labspec-summary-latest')).toHaveAttribute('data-state', 'not_attached'));
    expect(screen.getByTestId('labspec-summary-attachment')).toHaveTextContent('Not attached: no run was recording');
    expect(screen.getByTestId('labspec-target')).toHaveTextContent('None');
  });

  it('says spectra are not saved when no run is recording', async () => {
    stub({ ...base, state: 'watching', folder: 'C:\\LabSpec Data', enabled: true, units_cm1_confirmed: true });
    renderWithMantine(<LabSpecLive />);
    await waitFor(() => expect(screen.getByTestId('labspec-target')).toHaveTextContent('No run is recording'));
    expect(screen.getByTestId('labspec-waiting')).toBeInTheDocument();
  });

  it("confirms the format LabSpec is saving in from the newest file, and shows the camera image", async () => {
    stub({ ...base, state: 'watching', folder: 'C:\\Data\\Ice', enabled: true, units_cm1_confirmed: true, source: 'labspec_settings',
      format_seen: { format: 'LS6', name: 'water_01.l6m', utc: '2026-12-09T10:00:00Z' },
      latest_image: { id: 7, name: 'water_01.l6v', file_written_utc: '2026-12-09T10:00:00Z', width_px: 784, height_px: 688, um_per_px: 0.188, saved: null } });
    renderWithMantine(<LabSpecLive />);
    await waitFor(() => expect(screen.getByTestId('labspec-format')).toHaveAttribute('data-format', 'LS6'));
    expect(screen.getByTestId('labspec-format')).toHaveTextContent('Format confirmed: LS6 (from water_01.l6m)');
    expect(screen.getByTestId('labspec-image')).toHaveTextContent('0.188 µm/px (from LabSpec)');
    expect(screen.getByTestId('labspec-image').querySelector('img')?.getAttribute('src')).toContain('/api/labspec/latest-image?id=7');
    expect(screen.getByTestId('labspec-folder-shown')).toHaveTextContent("read from LabSpec's settings");
  });

  it('waits for the first file before naming the format, and warns what TXT leaves out', async () => {
    stub({ ...base, state: 'watching', folder: 'C:\\Data', enabled: true, units_cm1_confirmed: true });
    renderWithMantine(<LabSpecLive />);
    expect(await screen.findByTestId('labspec-format')).toHaveTextContent('Waiting for LabSpec');
    cleanup();
    stub({ ...base, state: 'watching', folder: 'C:\\Data', enabled: true, units_cm1_confirmed: true, format_seen: { format: 'TXT', name: 'a.txt', utc: '' } });
    renderWithMantine(<LabSpecLive />);
    await waitFor(() => expect(screen.getByTestId('labspec-format')).toHaveTextContent('TXT records no position unit and no times'));
  });

  it('imports the files already in the folder into the recording run', async () => {
    const posts: unknown[] = [];
    stub({ ...base, state: 'watching', folder: 'C:\\Data', enabled: true, units_cm1_confirmed: true,
      saving_to: { run_id: 'r1', name: 'Ice run', status: 'running' } });
    const inner = globalThis.fetch as unknown as (u: string, o?: RequestInit) => Promise<Response>;
    vi.stubGlobal('fetch', vi.fn(async (u: string, o?: RequestInit) => {
      if (String(u).includes('/api/labspec/import-existing')) {
        posts.push(JSON.parse(String(o?.body)));
        return { ok: true, status: 200, json: async () => ({ files: 3, saved: 2, skipped: 1, run_id: 'r1' }) } as Response;
      }
      return inner(u, o);
    }));
    renderWithMantine(<LabSpecLive />);
    fireEvent.click(await screen.findByTestId('labspec-import-existing'));
    expect(await screen.findByTestId('labspec-import-result')).toHaveTextContent('3 files read: 2 saved to the run, 1 skipped');
    expect(posts).toEqual([{}]);
  });

  it('flags a folder that has gone missing', async () => {
    stub({ ...base, state: 'folder_missing', folder: 'E:\\LabSpec', enabled: true, units_cm1_confirmed: true });
    renderWithMantine(<LabSpecLive />);
    await waitFor(() => expect(screen.getByTestId('labspec-state')).toHaveTextContent('folder not found'));
  });
});
