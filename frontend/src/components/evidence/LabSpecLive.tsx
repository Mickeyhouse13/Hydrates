/** LabSpec 6 live Raman: the watch-folder status, its setting, the newest spectrum and camera image LabSpec auto-saved.
 *  The app only reads LabSpec's auto-save folder; it never controls LabSpec. While a run records, each new
 *  spectrum is also saved to that run (the saved-spectra panel below then shows it). */
import { useEffect, useRef, useState } from 'react';
import { Alert, Badge, Button, Card, Checkbox, Group, SimpleGrid, Stack, Switch, Text, TextInput, Title } from '@mantine/core';
import { useAuth } from '../../hooks/auth';
import { get } from '../../utils/api';
import { fmtTs } from '../portal/format';
import { SpectrumView } from './SpectrumView';
import { PeakSummary } from './RamanPeakTracking';
import type { Peaks } from './peakMetrics';

export const LABSPEC_POLL_MS = 2000;
const BASE = import.meta.env.VITE_API_URL || '';

interface WatchEvent { ts_utc: string; kind: string; text: string }
interface LatestSummary {
  id: number; name: string; file: string; file_written_utc: string; layout: 'single' | 'array' | 'scan'; n_spectra: number; n_points: number;
  position: number | null; saved: { run_id: string; run_name: string | null; evidence_ids: string[] } | null;
  format?: 'LS6' | 'TXT'; position_unit?: string | null; position_axis?: string | null; acquired_utc?: string | null;
}
interface LatestImage {
  id: number; name: string; file_written_utc: string; width_px: number; height_px: number; um_per_px: number | null;
  saved: { run_id: string; run_name: string | null; evidence_id: string } | null;
}
export interface LabSpecStatus {
  state: 'not_configured' | 'off' | 'folder_missing' | 'watching'; folder: string | null; enabled: boolean; units_cm1_confirmed: boolean;
  watching_since_utc: string | null; last_scan_utc: string | null; scan_error: string | null; latest: LatestSummary | null;
  events: WatchEvent[]; saving_to: { run_id: string; name: string | null; status: string } | null;
  source?: 'labspec_settings' | 'operator' | null;
  format_seen?: { format: 'LS6' | 'TXT'; name: string; utc: string } | null; latest_image?: LatestImage | null;
  /** the newest file read, spectrum or image, and whether it was attached to a run */
  latest_received?: Received | null;
  /** files seen in the folder but not read yet: LabSpec may still be writing them */
  pending_files?: { name: string; file_written_utc: string }[];
}
export interface Received {
  kind: 'spectrum' | 'image'; id: number; name: string; file_written_utc: string; detected_utc: string | null;
  attached_to: { run_id: string; run_name: string | null } | null; not_saved_reason: 'no_run' | 'units_not_confirmed' | null;
}

/** Whether the newest file reached a run: attached, pending (still being written, or waiting on the units), or not attached. */
function attachment(s: LabSpecStatus): { state: 'attached' | 'pending' | 'not_attached' | 'none'; color: string; text: string } {
  const pend = s.pending_files ?? [];
  const r = s.latest_received;
  if (pend.length) return { state: 'pending', color: 'blue', text: `Pending: ${pend.length === 1 ? pend[0].name : `${pend.length} files`} still being written by LabSpec` };
  if (!r) return { state: 'none', color: 'gray', text: 'No file received yet' };
  if (r.attached_to) return { state: 'attached', color: 'green', text: `Attached to run ${r.attached_to.run_name || r.attached_to.run_id}` };
  if (r.not_saved_reason === 'units_not_confirmed') return { state: 'pending', color: 'orange', text: 'Pending: confirm the folder\'s units, then import it' };
  return { state: 'not_attached', color: 'orange', text: 'Not attached: no run was recording' };
}

/** Watcher state, the latest file received and where new files go, in one place. */
function WatchSummary({ status }: { status: LabSpecStatus }) {
  const a = attachment(status);
  const r = status.latest_received;
  const dest = status.saving_to;
  return (
    <SimpleGrid cols={{ base: 1, sm: 3 }} spacing="xs" mt="xs" data-testid="labspec-summary">
      <Stack gap={0} data-testid="labspec-summary-watcher">
        <Text size="xs" c="dimmed">Watcher</Text>
        <Text size="sm" fw={600}>{BADGE[status.state]?.text(status) ?? status.state}</Text>
        <Text size="xs" c="dimmed">{status.last_scan_utc ? `Last checked ${fmtTs(status.last_scan_utc)}` : 'Not checked yet'}</Text>
      </Stack>
      <Stack gap={0} data-testid="labspec-summary-latest" data-state={a.state}>
        <Text size="xs" c="dimmed">Latest file received</Text>
        <Text size="sm" fw={600}>{r ? `${r.name} (${r.kind === 'image' ? 'camera image' : 'spectrum'})` : '—'}</Text>
        {r && <Text size="xs" c="dimmed">written {fmtTs(r.file_written_utc)}{r.detected_utc ? ` · read ${fmtTs(r.detected_utc)}` : ''}</Text>}
        <Badge size="sm" variant="light" color={a.color} mt={2} style={{ alignSelf: 'flex-start' }} data-testid="labspec-summary-attachment">{a.text}</Badge>
      </Stack>
      <Stack gap={0} data-testid="labspec-target">
        <Text size="xs" c="dimmed">Destination run</Text>
        {dest ? <>
          <Text size="sm" fw={600}>{dest.name || dest.run_id}</Text>
          <Text size="xs" c="dimmed">New spectra are saved to run {dest.name || dest.run_id} ({dest.status}).</Text>
        </> : <>
          <Text size="sm" fw={600}>None</Text>
          <Text size="xs" c="dimmed">No run is recording: new spectra are shown here but not saved. Start a run to save them.</Text>
        </>}
      </Stack>
    </SimpleGrid>
  );
}
interface Latest extends LatestSummary { x: number[]; y: number[]; peaks?: Peaks }

const BADGE: Record<string, { color: string; text: (s: LabSpecStatus) => string }> = {
  watching: { color: 'green', text: () => 'Connected: watching the auto-save folder' },
  off: { color: 'gray', text: () => 'Not connected (watching is off)' },
  folder_missing: { color: 'red', text: () => 'Not connected: folder not found' },
  not_configured: { color: 'gray', text: () => 'Not connected' },
};

function Settings({ status, onSaved }: { status: LabSpecStatus | null; onSaved: (s: LabSpecStatus) => void }) {
  const { canWrite, readOnlyHint } = useAuth();
  const [folder, setFolder] = useState(status?.folder ?? '');
  const [units, setUnits] = useState(status?.units_cm1_confirmed ?? false);
  const [enabled, setEnabled] = useState(!status || status.state === 'not_configured' ? true : status.enabled);   // first setup: on
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [detected, setDetected] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    get<{ detected: { folder: string } | null }>('/api/labspec/detect')
      .then((d) => { if (alive) setDetected(d?.detected?.folder ?? null); }).catch(() => undefined);
    return () => { alive = false; };
  }, []);
  const save = async () => {
    setBusy(true); setErr(null);
    try {
      const r = await fetch(`${BASE}/api/labspec/config`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ folder, units_cm1_confirmed: units, enabled }) });
      const body = await r.json().catch(() => ({}));
      if (!r.ok) setErr(body.error ?? `Could not save (${r.status}).`); else onSaved(body as LabSpecStatus);
    } catch { setErr('The app server could not be reached.'); }
    setBusy(false);
  };
  return (
    <Stack gap={6} data-testid="labspec-settings">
      <Text size="xs" c="dimmed">
        In LabSpec 6, open Acquisition › Tags &amp; Auto Save: tick Auto save Data and Video, keep Data format LS6 (recommended: it records units
        and times; TXT also works), and pick the data folder with the folder button beside it. Enter the same folder here.
        Only files LabSpec writes after you press Save are read; nothing in the folder is changed.
      </Text>
      <TextInput label="LabSpec auto-save folder" placeholder="e.g. C:\Users\LabRAM\Documents\LabSpec Data" value={folder}
        onChange={(e) => setFolder(e.currentTarget.value)} data-testid="labspec-folder" />
      {detected && detected !== folder && (
        <Group gap="xs" wrap="nowrap" data-testid="labspec-detected">
          <Text size="xs" c="dimmed">
            LabSpec's last saved Auto save folder: {detected}. LabSpec is shared, so check it is yours.
          </Text>
          <Button size="compact-xs" variant="light" onClick={() => setFolder(detected)} data-testid="labspec-use-detected">Use this</Button>
        </Group>
      )}
      <Checkbox label="This folder holds LabSpec Raman data, with Raman shift in cm⁻¹ (LS6 files state their units; TXT exports do not)"
        checked={units} onChange={(e) => setUnits(e.currentTarget.checked)} data-testid="labspec-units" />
      <Switch label="Watch this folder" checked={enabled} onChange={(e) => setEnabled(e.currentTarget.checked)} data-testid="labspec-enabled" />
      {err && <Alert color="red" variant="light" data-testid="labspec-settings-error">{err}</Alert>}
      <Group justify="flex-end">
        <Button size="xs" onClick={() => void save()} loading={busy} disabled={!canWrite || !folder.trim()} title={canWrite ? undefined : readOnlyHint}
          data-testid="labspec-save">Save</Button>
      </Group>
    </Stack>
  );
}

const unitText = (u: string | null | undefined) => (u === 'um' ? 'µm' : u ?? 'unit not stated');

function FormatLine({ status }: { status: LabSpecStatus }) {
  const f = status.format_seen;
  if (status.state !== 'watching') return null;
  if (!f) return <Text size="xs" c="dimmed" mt={4} data-testid="labspec-format">Waiting for LabSpec's first file to confirm the save format (LS6 or TXT).</Text>;
  return (
    <Text size="xs" mt={4} data-testid="labspec-format" data-format={f.format}>
      Format confirmed: <b>{f.format}</b> (from {f.name}).
      {f.format === 'TXT' ? ' TXT records no position unit and no times, so a scan’s points share the file’s time. LS6 records both.' : ''}
    </Text>
  );
}

/** Saves what is already in the folder (watching only reads new files) to the run chosen above, or the recording one. */
function ImportExisting({ status, onDone }: { status: LabSpecStatus; onDone: () => void }) {
  const { canWrite, readOnlyHint } = useAuth();
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const run = new URLSearchParams(window.location.search).get('run');
  if (status.state !== 'watching' || (!run && !status.saving_to)) return null;
  const go = async () => {
    setBusy(true); setMsg(null);
    try {
      const r = await fetch(`${BASE}/api/labspec/import-existing`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(run ? { run } : {}) });
      const b = await r.json().catch(() => ({}));
      if (!r.ok) setMsg({ ok: false, text: b.error ?? `Could not import (${r.status}).` });
      else { setMsg({ ok: true, text: `${b.files} files read: ${b.saved} saved to the run${b.skipped ? `, ${b.skipped} skipped (see Activity)` : ''}.` }); onDone(); }
    } catch { setMsg({ ok: false, text: 'The app server could not be reached.' }); }
    setBusy(false);
  };
  return (
    <Group gap="xs" mt={6} wrap="nowrap">
      <Button size="compact-xs" variant="light" loading={busy} onClick={() => void go()} disabled={!canWrite} title={canWrite ? undefined : readOnlyHint}
        data-testid="labspec-import-existing">Import files already in this folder</Button>
      {msg && <Text size="xs" c={msg.ok ? 'green' : 'red'} data-testid="labspec-import-result">{msg.text}</Text>}
    </Group>
  );
}

export function LabSpecLive({ onNewSaved }: { onNewSaved?: () => void }) {
  const [status, setStatus] = useState<LabSpecStatus | null>(null);
  const [unreachable, setUnreachable] = useState(false);
  const [latest, setLatest] = useState<Latest | null>(null);
  const [editing, setEditing] = useState(false);
  const lastId = useRef<number | null>(null);
  const savedCb = useRef(onNewSaved);
  useEffect(() => { savedCb.current = onNewSaved; }, [onNewSaved]);

  useEffect(() => {
    let alive = true;
    const read = async () => {
      try {
        const s = await get<LabSpecStatus>('/api/labspec/status');
        if (!alive) return;
        if (!s || typeof s.state !== 'string') { setUnreachable(true); return; }
        setStatus(s); setUnreachable(false);
        const id = s.latest?.id ?? null;
        if (id !== null && id !== lastId.current) {
          lastId.current = id;
          const l = await get<{ latest: Latest | null }>('/api/labspec/latest');
          if (alive && l.latest) setLatest(l.latest);
          if (s.latest?.saved) savedCb.current?.();
        }
      } catch { if (alive) setUnreachable(true); }
    };
    void read();
    const t = setInterval(() => void read(), LABSPEC_POLL_MS);
    return () => { alive = false; clearInterval(t); };
  }, []);

  const badge = BADGE[status?.state ?? 'not_configured'];
  const showSettings = editing || (status !== null && status.state === 'not_configured');
  return (
    <Card withBorder p="sm" data-testid="labspec-status">
      <Group justify="space-between" wrap="nowrap">
        <Text fw={600}>LabSpec 6 integration</Text>
        <Group gap="xs" wrap="nowrap">
          <Badge color={badge.color} variant="light" data-testid="labspec-state" data-state={status?.state ?? 'unknown'}>{badge.text(status as LabSpecStatus)}</Badge>
          {status && status.state !== 'not_configured' && (
            <Button size="compact-xs" variant="subtle" onClick={() => setEditing((v) => !v)} data-testid="labspec-edit">{editing ? 'Close' : 'Change folder'}</Button>
          )}
        </Group>
      </Group>
      {unreachable && <Text size="xs" c="dimmed" mt={4}>The LabSpec watch status could not be read from the app server.</Text>}
      {status?.folder && (
        <Text size="xs" c="dimmed" mt={4} data-testid="labspec-folder-shown">
          Folder: {status.folder}{status.source === 'labspec_settings' ? " (LabSpec's Auto save folder, read from LabSpec's settings)" : ''}
          {status.watching_since_utc ? ` · new files since ${fmtTs(status.watching_since_utc)}` : ''}
        </Text>
      )}
      {status && <FormatLine status={status} />}
      {status?.state === 'watching' && <WatchSummary status={status} />}
      {status && <ImportExisting status={status} onDone={() => savedCb.current?.()} />}
      {status?.scan_error && <Alert color="red" variant="light" mt={6}>The folder could not be read: {status.scan_error}</Alert>}
      {showSettings && <Card withBorder p="sm" mt="sm"><Settings status={status} onSaved={(s) => { setStatus(s); setEditing(false); }} /></Card>}

      {latest && (
        <Stack gap={4} mt="sm" data-testid="labspec-latest" data-id={latest.id}>
          <Group justify="space-between">
            <Title order={6}>Latest LabSpec spectrum</Title>
            <Badge size="sm" variant="light" color={latest.saved ? 'green' : 'gray'} data-testid="labspec-latest-saved">
              {latest.saved ? `Saved to ${latest.saved.run_name || latest.saved.run_id}` : 'Not saved'}
            </Badge>
          </Group>
          <SpectrumView raw={{ x: latest.x, y: latest.y }} view="raw" markers={[]} showReference={false} />
          <PeakSummary peaks={latest.peaks} />
          <Text size="xs" c="dimmed" data-testid="labspec-latest-facts">
            {latest.name} · written {fmtTs(latest.file_written_utc)} · {latest.n_points} points
            {latest.format ? ` · ${latest.format}` : ''}
            {latest.n_spectra > 1 ? ` · scan of ${latest.n_spectra} spectra, showing the last (${latest.position_axis ?? 'position'} ${latest.position} ${unitText(latest.position_unit)})` : ''}
          </Text>
        </Stack>
      )}
      {status?.latest_image && (
        <Stack gap={2} mt="sm" data-testid="labspec-image" data-id={status.latest_image.id}>
          <Title order={6}>Latest camera image</Title>
          <img src={`${BASE}/api/labspec/latest-image?id=${status.latest_image.id}`} alt={`Camera image ${status.latest_image.name}`}
            style={{ maxWidth: 420, width: '100%', borderRadius: 4 }} />
          <Text size="xs" c="dimmed">
            {status.latest_image.name} · {status.latest_image.width_px} × {status.latest_image.height_px} px
            {status.latest_image.um_per_px ? ` · ${status.latest_image.um_per_px.toFixed(3)} µm/px (from LabSpec)` : ''}
            {status.latest_image.saved ? ` · saved to ${status.latest_image.saved.run_name || status.latest_image.saved.run_id}` : ' · not saved'}
          </Text>
        </Stack>
      )}
      {status?.state === 'watching' && !latest && (
        <Text size="xs" c="dimmed" mt="sm" data-testid="labspec-waiting">Waiting for LabSpec to save an acquisition…</Text>
      )}
      {status && status.events.length > 0 && (
        <details style={{ marginTop: 8 }}>
          <summary><Text span size="xs">Activity ({status.events.length})</Text></summary>
          <Stack gap={2} mt={4} data-testid="labspec-events">
            {status.events.map((e, i) => <Text key={`${e.ts_utc}-${i}`} size="xs" c={e.kind === 'error' || e.kind === 'skipped' ? 'orange' : undefined}>{fmtTs(e.ts_utc)} · {e.text}</Text>)}
          </Stack>
        </details>
      )}
    </Card>
  );
}
