/** Live Imaging run evidence view: saved frames of one run open with the camera offline. The operator imports a frame (or saves the
 *  current preview frame), marks a candidate onset or a hydrate-front position on it, and finds the same frame again from the portal. */
import { useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Alert, Anchor, Badge, Button, Card, Grid, Group, Modal, NativeSelect, NumberInput, SegmentedControl, Stack, Text, TextInput, Title } from '@mantine/core';
import { useAuth } from '../../hooks/auth';
import { useEvidenceRunChoice, useRunEvidence, useRunTimeBasis } from '../../hooks/useRunEvidence';
import { portalApi } from '../../utils/portalApi';
import { fileToBase64, newRequestId, separation, verifiedScale } from '../../utils/evidenceMarks';
import { buildTimeBody, EMPTY_TIME, type TimeFieldsValue } from '../../utils/evidenceTime';
import { videoFrameUrl } from '../../utils/api';
import type { PortalEvidence, PortalRow } from '../../types/portal';
import { ImportTarget } from './ImportTarget';
import { fmtTs } from '../portal/format';
import { FrameViewer, type PendingMark } from './FrameViewer';
import { RunPicker } from './RunPicker';
import { TimeFields } from './TimeFields';

const KIND_LABEL = { candidate_onset: 'Candidate onset', front_position: 'Front position' } as const;

function FrameImportModal({ runKey, run, opened, onClose, onSaved }: { runKey: string; run: PortalRow | null; opened: boolean; onClose: () => void; onSaved: (e: PortalEvidence) => void }) {
  const basis = useRunTimeBasis(runKey);
  const [file, setFile] = useState<File | null>(null);
  const [note, setNote] = useState('');
  const [time, setTime] = useState<TimeFieldsValue>(EMPTY_TIME);
  const [um, setUm] = useState<string | number>('');
  const [sigma, setSigma] = useState<string | number>('');
  const [ref, setRef] = useState('');
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const requestId = useRef(newRequestId());
  const save = async () => {
    if (!file) { setErr('Choose a PNG or JPEG image.'); return; }
    const t = buildTimeBody(time, basis);
    if (!t.ok) { setErr(t.error); return; }
    const anyCal = um !== '' || sigma !== '' || ref.trim() !== '';
    setBusy(true); setErr(null);
    const r = await portalApi.importFrame(runKey, {
      request_id: requestId.current, filename: file.name, content_base64: await fileToBase64(file), source: 'file_import',
      source_note: note.trim() || undefined, acquired_utc: t.acquired_utc, alignment: t.alignment,
      calibration: anyCal ? { um_per_px: Number(um), um_per_px_sigma: Number(sigma), reference: ref } : undefined,
    });
    setBusy(false);
    if (!r.ok) { setErr(r.error.error); return; }         // the same request id is kept, so a retry cannot write twice
    requestId.current = newRequestId();
    onSaved(r.data.evidence);
  };
  return (
    <Modal opened={opened} onClose={onClose} title="Import a saved frame" size="lg">
      <Stack gap="sm" data-testid="frame-import">
        <ImportTarget runKey={runKey} run={run} what="frame" />
        <Text size="xs" c="dimmed">Accepted: PNG or JPEG, up to 20 MB and 40 megapixels. The original file is stored unchanged.</Text>
        <input type="file" accept="image/png,image/jpeg" data-testid="frame-file" onChange={(e) => setFile(e.currentTarget.files?.[0] ?? null)} />
        <TextInput label="Frame source (optional)" placeholder="e.g. bench microscope, camera 2" value={note} onChange={(e) => setNote(e.currentTarget.value)} />
        <TimeFields value={time} onChange={setTime} basis={basis} testid="frame-time" />
        <Text size="sm" fw={600}>Pixel scale (optional)</Text>
        <Group grow align="flex-start">
          <NumberInput label="µm per pixel" value={um} onChange={setUm} min={0} decimalScale={6} data-testid="frame-um" />
          <NumberInput label="Uncertainty (µm per pixel)" value={sigma} onChange={setSigma} min={0} decimalScale={6} data-testid="frame-sigma" />
        </Group>
        <TextInput label="Calibration reference" placeholder="e.g. stage micrometer, 2026-02-01" value={ref} onChange={(e) => setRef(e.currentTarget.value)} data-testid="frame-calref" />
        <Text size="xs" c="dimmed">A scale bar and physical distances are shown only when all three are given. Without them the frame shows pixel coordinates only.</Text>
        {err && <Alert color="red" variant="light" data-testid="frame-import-error">{err}</Alert>}
        <Group justify="flex-end"><Button onClick={() => void save()} loading={busy} data-testid="frame-import-submit">Save frame to this run</Button></Group>
      </Stack>
    </Modal>
  );
}

/** allowPreviewCapture: offer "Save current preview frame" (a standalone camera's live preview). The Lab Controller
 *  workstation has no such camera, so its view leaves the button out. */
export function FrameEvidencePanel({ allowPreviewCapture = true }: { allowPreviewCapture?: boolean } = {}) {
  const { canWrite, readOnlyHint } = useAuth();
  const { runKey, rows, setRun, item, setItem } = useEvidenceRunChoice();
  const { items, error, loading, reload } = useRunEvidence(runKey);
  const frames = (items ?? []).filter((e) => e.kind === 'image' && e.dimensions);
  const current = frames.find((f) => f.id === item) ?? frames[0] ?? null;
  const [importing, setImporting] = useState(false);
  const [mode, setMode] = useState<'candidate_onset' | 'front_position'>('candidate_onset');
  const [pending, setPending] = useState<PendingMark | null>(null);
  const [markNote, setMarkNote] = useState('');
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const markId = useRef(newRequestId());

  const choose = (id: string) => { setItem(id); setPending(null); setMsg(null); };
  const saveMark = async () => {
    if (!current || !pending || !runKey) return;
    const r = await portalApi.addObservation(runKey, { request_id: markId.current, evidence_id: current.id, kind: mode, x_px: pending.x, y_px: pending.y, note: markNote.trim() || undefined });
    if (!r.ok) { setMsg({ ok: false, text: r.error.error }); return; }
    markId.current = newRequestId();
    setPending(null); setMarkNote(''); setMsg({ ok: true, text: `${KIND_LABEL[mode]} saved at x ${r.data.observation.data.x_px} px, y ${r.data.observation.data.y_px} px.` });
    reload();
  };
  const savePreview = async () => {
    if (!runKey) return;
    setMsg(null);
    try {
      const resp = await fetch(videoFrameUrl());
      if (!resp.ok) { setMsg({ ok: false, text: 'No live preview frame is available (the camera is offline). Import a saved frame instead.' }); return; }
      const r = await portalApi.importFrame(runKey, { request_id: newRequestId(), filename: 'preview_frame.jpg', content_base64: await fileToBase64(await resp.blob()), source: 'preview_frame' });
      if (!r.ok) { setMsg({ ok: false, text: r.error.error }); return; }
      setItem(r.data.evidence.id); reload(); setMsg({ ok: true, text: 'The current preview frame was saved to this run.' });
    } catch { setMsg({ ok: false, text: 'The preview could not be read.' }); }
  };

  const sep = current ? separation(current.observations, current.calibration) : null;
  const cal = current ? verifiedScale(current.calibration) : null;
  return (
    <Stack gap="sm" data-testid="run-frame-evidence">
      <Title order={4}>Run evidence — saved frames</Title>
      <Text size="sm" c="dimmed">Saved frames open from the run record, with or without a camera connected.</Text>
      <Group align="flex-end" gap="sm" wrap="wrap">
        <RunPicker rows={rows} value={runKey} onChange={setRun} />
        {runKey && (
          <NativeSelect label="Frame" data-testid="frame-select" value={current?.id ?? ''} onChange={(e) => choose(e.currentTarget.value)} disabled={frames.length === 0}
            data={frames.length ? frames.map((f, i) => ({ value: f.id, label: `Frame ${i + 1} — ${f.acquired_utc ? fmtTs(f.acquired_utc) : f.imported_utc ? `imported ${fmtTs(f.imported_utc)}` : f.file}` })) : [{ value: '', label: 'No saved frames' }]} />
        )}
        {runKey && <Button variant="light" onClick={() => setImporting(true)} disabled={!canWrite} title={canWrite ? undefined : readOnlyHint} data-testid="frame-import-open">Import frame</Button>}
        {runKey && allowPreviewCapture && <Button variant="subtle" onClick={() => void savePreview()} disabled={!canWrite} title={canWrite ? undefined : readOnlyHint} data-testid="frame-save-preview">Save current preview frame</Button>}
      </Group>
      {msg && <Alert color={msg.ok ? 'green' : 'orange'} variant="light" data-testid="frame-message">{msg.text}</Alert>}
      {error && <Alert color="red" variant="light">{error}</Alert>}
      {runKey && !loading && !error && frames.length === 0 && <Alert color="gray" variant="light" data-testid="frame-none">No saved frames for this run yet. Import one to review and mark it.</Alert>}
      {!runKey && <Text size="sm" c="dimmed" data-testid="frame-pick-run">Choose a saved run to review its microscope frames.</Text>}
      {runKey && current && current.dimensions && (
        <Grid>
          <Grid.Col span={{ base: 12, md: 8 }}>
            <Card withBorder p="sm">
              <FrameViewer src={portalApi.evidenceUrl(runKey, current.file)} alt={`Saved frame ${current.file}`} width={current.dimensions.width_px} height={current.dimensions.height_px}
                calibration={current.calibration} observations={current.observations} pending={pending} onPlace={canWrite ? setPending : undefined} />
              <Text size="xs" c="dimmed" mt={4}>{current.dimensions.width_px} × {current.dimensions.height_px} px{canWrite ? ' — click the frame to place a mark' : ''}</Text>
            </Card>
          </Grid.Col>
          <Grid.Col span={{ base: 12, md: 4 }}>
            <Card withBorder p="sm" data-testid="frame-side">
              <Stack gap={4}>
                <Text size="sm" data-testid="frame-run-id">Run ID: <Text span fw={600}>{current.run_id ?? runKey}</Text></Text>
                <Text size="sm" data-testid="frame-source">Source: {current.source === 'preview_frame' ? 'saved preview frame' : current.source === 'file_import' ? 'imported file' : current.source ?? 'not recorded'}{current.source_note ? ` — ${current.source_note}` : ''}</Text>
                <Text size="sm" data-testid="frame-acquired">Acquired: {current.acquired_utc ? `${fmtTs(current.acquired_utc)} (${(current.acquisition_timestamp_source ?? '').replace(/_/g, ' ')})` : 'no acquisition timestamp recorded'}</Text>
                <Text size="xs" c="dimmed" data-testid="frame-imported">Saved to this run: {current.imported_utc ? fmtTs(current.imported_utc) : current.captured_utc ? fmtTs(current.captured_utc) : 'not recorded'}</Text>
                <Text size="sm" data-testid="frame-calibration">{cal ? `Calibration: ${cal.um_per_px} ± ${cal.um_per_px_sigma} µm/px — ${cal.reference}` : 'Calibration: none recorded — pixel coordinates only'}</Text>
                <Group gap={6}>
                  <Badge size="xs" variant="light" color={current.alignment ? 'green' : 'gray'} data-testid="frame-alignment">{current.alignment ? `Aligned (${current.alignment.offset_s} s)` : 'Time alignment unknown'}</Badge>
                  {current.chart_link && <Anchor component={Link} to={current.chart_link} size="xs" data-testid="frame-chart-link">Open chart interval</Anchor>}
                </Group>
                <Anchor component={Link} to={current.open_link} size="xs" data-testid="frame-portal-link">Open in the Experimental Portal</Anchor>
              </Stack>
            </Card>
            <Card withBorder p="sm" mt="sm">
              <Title order={6} mb={6}>Mark this frame</Title>
              <SegmentedControl fullWidth size="xs" value={mode} onChange={(v) => setMode(v as typeof mode)} disabled={!canWrite} data-testid="mark-mode"
                data={[{ value: 'candidate_onset', label: 'Candidate onset' }, { value: 'front_position', label: 'Front position' }]} />
              {pending && (
                <Stack gap={6} mt="xs" data-testid="mark-pending-panel">
                  <Text size="sm" data-testid="mark-pending-coords">{KIND_LABEL[mode]}: x {pending.x.toFixed(1)} px, y {pending.y.toFixed(1)} px</Text>
                  <TextInput size="xs" placeholder="Note (optional)" value={markNote} onChange={(e) => setMarkNote(e.currentTarget.value)} />
                  <Group gap="xs"><Button size="xs" onClick={() => void saveMark()} data-testid="mark-save">Save mark</Button><Button size="xs" variant="subtle" onClick={() => setPending(null)}>Cancel</Button></Group>
                </Stack>
              )}
              <Text size="xs" c="dimmed" mt={6}>A candidate onset is an operator observation, not a chemical identification.</Text>
              <Stack gap={2} mt="xs" data-testid="mark-list">
                {current.observations.map((o) => (
                  <Text key={o.id} size="xs" data-testid="mark-row">{KIND_LABEL[o.kind as keyof typeof KIND_LABEL]}: x {o.data.x_px} px, y {o.data.y_px} px{cal ? ` (${((o.data.x_px as number) * cal.um_per_px).toFixed(1)}, ${((o.data.y_px as number) * cal.um_per_px).toFixed(1)} µm)` : ''}{o.actor ? ` — ${o.actor}` : ''}</Text>
                ))}
                {sep && <Text size="xs" fw={600} data-testid="mark-separation">Onset to front: {sep.px.toFixed(1)} px{sep.physical ? ` = ${sep.physical.um.toFixed(1)} µm (scale uncertainty ±${sep.physical.um_sigma.toFixed(1)} µm)` : ''}</Text>}
              </Stack>
            </Card>
          </Grid.Col>
        </Grid>
      )}
      {runKey && importing && <FrameImportModal runKey={runKey} run={rows?.find((r) => r.key === runKey) ?? null} opened onClose={() => setImporting(false)} onSaved={(e) => { setImporting(false); setItem(e.id); reload(); setMsg({ ok: true, text: 'Frame saved to this run.' }); }} />}
    </Stack>
  );
}
