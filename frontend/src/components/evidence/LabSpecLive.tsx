/** LabSpec 6 live Raman: the watch-folder status, its setting, and the newest spectrum LabSpec auto-saved.
 *  The app only reads LabSpec's auto-save folder; it never controls LabSpec. While a run records, each new
 *  spectrum is also saved to that run (the saved-spectra panel below then shows it). */
import { useEffect, useRef, useState } from 'react';
import { Alert, Badge, Button, Card, Checkbox, Group, Stack, Switch, Text, TextInput, Title } from '@mantine/core';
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
  id: number; name: string; file: string; file_written_utc: string; layout: 'single' | 'array'; n_spectra: number; n_points: number;
  position: number | null; saved: { run_id: string; run_name: string | null; evidence_ids: string[] } | null;
}
export interface LabSpecStatus {
  state: 'not_configured' | 'off' | 'folder_missing' | 'watching'; folder: string | null; enabled: boolean; units_cm1_confirmed: boolean;
  watching_since_utc: string | null; last_scan_utc: string | null; scan_error: string | null; latest: LatestSummary | null;
  events: WatchEvent[]; saving_to: { run_id: string; name: string | null; status: string } | null;
  source?: 'labspec_settings' | 'operator' | null; ls6_files?: { count: number; latest_name: string } | null;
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
        In LabSpec 6, open Acquisition › Tags &amp; Auto Save, tick Auto save, choose TXT, and note the main data folder. Enter that folder here.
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
      <Checkbox label="This folder holds LabSpec Raman exports, with Raman shift in cm⁻¹ (LabSpec's text export does not state units)"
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
      {status?.ls6_files && (
        <Alert color="orange" variant="light" mt={6} data-testid="labspec-ls6">
          LabSpec is saving in LS6 format ({status.ls6_files.latest_name}), which this app cannot read. In LabSpec, open
          Acquisition › Tags &amp; Auto Save and set <b>Data format</b> to <b>TXT</b>; the next acquisition then appears here.
        </Alert>
      )}
      {status?.state === 'watching' && (
        <Text size="sm" mt={4} data-testid="labspec-target">
          {status.saving_to
            ? <>New spectra are saved to run <b>{status.saving_to.name || status.saving_to.run_id}</b> ({status.saving_to.status}).</>
            : 'No run is recording: new spectra are shown here but not saved. Start a run to save them.'}
        </Text>
      )}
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
            {latest.layout === 'array' ? ` · scan of ${latest.n_spectra} spectra, showing the last (position ${latest.position}, unit not stated)` : ''}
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
