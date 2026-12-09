/** Raman run evidence view: import a LabSpec plain-text export (preview before saving), review Raw and Processed views,
 *  run the basic baseline/peak workflow, and keep operator-reviewed peak markers. Saved spectra open with no instrument connected. */
import { useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Alert, Anchor, Badge, Button, Card, Checkbox, Code, Grid, Group, Modal, NativeSelect, NumberInput, SegmentedControl, Stack, Table, Text, TextInput, Title } from '@mantine/core';
import { useAuth } from '../../hooks/auth';
import { useEvidenceRunChoice, useRunEvidence, useRunTimeBasis, useSpectrumFile } from '../../hooks/useRunEvidence';
import { portalApi } from '../../utils/portalApi';
import { fileToBase64, newRequestId } from '../../utils/evidenceMarks';
import { buildTimeBody, EMPTY_TIME, type TimeFieldsValue } from '../../utils/evidenceTime';
import type { EvidenceFormats, EvidenceObservation, PortalEvidence, PortalRow, ProcessingParams, ProcessingResult, RamanPreview } from '../../types/portal';
import { ImportTarget } from './ImportTarget';
import { fmtTs } from '../portal/format';
import { RunPicker } from './RunPicker';
import { SpectrumView } from './SpectrumView';
import { TimeFields } from './TimeFields';
import { useEffect } from 'react';

function Formats() {
  const [f, setF] = useState<EvidenceFormats | null>(null);
  useEffect(() => { let alive = true; void portalApi.evidenceFormats().then((r) => { if (alive && r.ok) setF(r.data); }); return () => { alive = false; }; }, []);
  if (!f) return null;
  const r = f.raman;
  return (
    <Alert color="blue" variant="light" title="Accepted LabSpec export" data-testid="raman-formats">
      <Text size="xs">{r.layout}.</Text>
      <Text size="xs">Delimiters: {r.delimiters.join(', ')}. Decimal: {r.decimal}. Units: Raman shift in {r.x_units.join(' / ')}. Column-name row: {r.optional_column_names}. Header lines: {r.optional_header_lines}.</Text>
      <Text size="xs">{r.min_points}–{r.max_points.toLocaleString()} points, up to {r.max_bytes / (1024 * 1024)} MB, {r.encodings.join(' / ')}.</Text>
    </Alert>
  );
}

function RamanImportModal({ runKey, run, onClose, onSaved }: { runKey: string; run: PortalRow | null; onClose: () => void; onSaved: (e: PortalEvidence) => void }) {
  const basis = useRunTimeBasis(runKey);
  const [file, setFile] = useState<{ name: string; b64: string } | null>(null);
  const [preview, setPreview] = useState<RamanPreview | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [time, setTime] = useState<TimeFieldsValue>(EMPTY_TIME);
  const [location, setLocation] = useState('');
  const [assume, setAssume] = useState(false);
  const requestId = useRef(newRequestId());
  const pick = async (f: File | null) => {
    setPreview(null); setErr(null); setFile(null);
    if (!f) return;
    const b64 = await fileToBase64(f);
    setFile({ name: f.name, b64 });
    const r = await portalApi.previewRaman(runKey, { filename: f.name, content_base64: b64 });
    if (r.ok) setPreview(r.data.preview); else setErr(r.error.error);
  };
  const save = async () => {
    if (!file || !preview) return;
    const t = buildTimeBody(time, basis);
    if (!t.ok) { setErr(t.error); return; }
    setBusy(true); setErr(null);
    const r = await portalApi.importRaman(runKey, { request_id: requestId.current, filename: file.name, content_base64: file.b64, acquired_utc: t.acquired_utc, alignment: t.alignment,
      sample_location: location.trim() || undefined, assume_cm1: !preview.units_stated && assume ? true : undefined });
    setBusy(false);
    if (!r.ok) { setErr(r.error.error); return; }
    requestId.current = newRequestId();
    onSaved(r.data.evidence);
  };
  const header = preview ? Object.entries(preview.header) : [];
  return (
    <Modal opened onClose={onClose} title="Import LabSpec export" size="xl">
      <Stack gap="sm" data-testid="raman-import">
        <ImportTarget runKey={runKey} run={run} what="spectrum" />
        <Formats />
        <input type="file" accept=".txt,.tsv,.csv,text/plain" data-testid="raman-file" onChange={(e) => void pick(e.currentTarget.files?.[0] ?? null)} />
        {err && <Alert color="red" variant="light" data-testid="raman-import-error">{err}</Alert>}
        {preview && (
          <>
            <Group gap="xs" data-testid="raman-preview-facts">
              <Badge variant="light">{preview.n_points} points</Badge>
              <Badge variant="light" color="gray">delimiter: {preview.delimiter}</Badge>
              <Badge variant="light" color="gray">{preview.x_min}–{preview.x_max} cm⁻¹ ({preview.order})</Badge>
              <Badge variant="light" color={preview.units_stated ? 'green' : 'orange'}>{preview.units_stated ? `units stated: ${preview.column_names?.join(' | ')}` : 'units not stated in the file'}</Badge>
            </Group>
            <SpectrumView raw={{ x: preview.x, y: preview.y }} view="raw" markers={[]} showReference={false} />
            <Text size="xs" c="dimmed">Preview only — nothing is saved until you press Save.</Text>
            {preview.warnings.map((w) => <Alert key={w} color="orange" variant="light" data-testid="raman-preview-warning">{w}</Alert>)}
            {!preview.units_stated && <Checkbox label="Column one is Raman shift in cm⁻¹ (confirm to save)" checked={assume} onChange={(e) => setAssume(e.currentTarget.checked)} data-testid="raman-assume" />}
            {header.length > 0 && (
              <Table withTableBorder data-testid="raman-header-table"><Table.Tbody>{header.map(([k, v]) => <Table.Tr key={k}><Table.Td><Text size="xs" fw={600}>{k}</Text></Table.Td><Table.Td><Text size="xs">{v}</Text></Table.Td></Table.Tr>)}</Table.Tbody></Table>
            )}
            <Text size="xs" c="dimmed">Instrument metadata is saved exactly as the file states it. A date in the header is not used as the acquisition time unless you enter it below.</Text>
            <TimeFields value={time} onChange={setTime} basis={basis} testid="raman-time" />
            <TextInput label="Sample location (optional)" placeholder="e.g. capillary 2, 3 mm from the inlet" value={location} onChange={(e) => setLocation(e.currentTarget.value)} data-testid="raman-location" />
            <Group justify="flex-end"><Button onClick={() => void save()} loading={busy} disabled={!preview.units_stated && !assume} data-testid="raman-import-submit">Save spectrum to this run</Button></Group>
          </>
        )}
      </Stack>
    </Modal>
  );
}

const STATUS_COLOR: Record<string, string> = { manual: 'violet', suggested: 'gray', confirmed: 'green', rejected: 'red' };
const STATUS_LABEL: Record<string, string> = { manual: 'Manual marker', suggested: 'Algorithm suggestion', confirmed: 'Confirmed identification', rejected: 'Rejected' };

function PeakRow({ o, canWrite, onReview }: { o: EvidenceObservation; canWrite: boolean; onReview: (o: EvidenceObservation, status: 'confirmed' | 'rejected', assignment?: string) => Promise<string | null> }) {
  const [assignment, setAssignment] = useState('');
  const [err, setErr] = useState<string | null>(null);
  return (
    <Stack gap={2} data-testid="peak-row" data-status={o.status}>
      <Group gap={6} wrap="nowrap">
        <Text size="xs">{(o.data.position_cm1 as number).toFixed(1)} cm⁻¹</Text>
        <Badge size="xs" color={STATUS_COLOR[o.status]} variant="light" data-testid="peak-status">{STATUS_LABEL[o.status] ?? o.status}</Badge>
        {o.status === 'confirmed' && <Text size="xs" fw={600}>{o.assignment}</Text>}
      </Group>
      {(o.status === 'manual' || o.status === 'suggested') && canWrite && (
        <Group gap={4} wrap="nowrap">
          <TextInput size="xs" placeholder="Assignment" value={assignment} onChange={(e) => setAssignment(e.currentTarget.value)} data-testid="peak-assignment" />
          <Button size="compact-xs" onClick={async () => setErr(await onReview(o, 'confirmed', assignment))} data-testid="peak-confirm">Confirm</Button>
          <Button size="compact-xs" variant="subtle" color="red" onClick={async () => setErr(await onReview(o, 'rejected'))}>Reject</Button>
        </Group>
      )}
      {err && <Text size="xs" c="red">{err}</Text>}
    </Stack>
  );
}

/** refreshKey: bump it to re-read the run's spectra (the LabSpec watch folder saved a new one). */
export function SpectrumEvidencePanel({ refreshKey = 0 }: { refreshKey?: number } = {}) {
  const { canWrite, readOnlyHint } = useAuth();
  const { runKey, rows, setRun, item, setItem } = useEvidenceRunChoice();
  const { items, error, loading, reload } = useRunEvidence(runKey);
  useEffect(() => { if (refreshKey > 0) reload(); }, [refreshKey, reload]);
  const spectra = (items ?? []).filter((e) => e.kind === 'raman');
  const current = spectra.find((s) => s.id === item) ?? spectra[0] ?? null;
  const raw = useSpectrumFile(runKey, current?.file ?? null);
  const [procFile, setProcFile] = useState<string | null>(null);
  const procSaved = useSpectrumFile(runKey, current && current.processing.some((p) => p.file === procFile) ? procFile : null);
  const [preview, setPreview] = useState<ProcessingResult | null>(null);
  const [view, setView] = useState<'raw' | 'processed'>('raw');
  const [reference, setReference] = useState(false);
  const [importing, setImporting] = useState(false);
  const [pendingPeak, setPendingPeak] = useState<{ cm1: number; y: number } | null>(null);
  const [params, setParams] = useState({ method: 'polynomial' as 'none' | 'polynomial', order: 3, iterations: 50, prominence: 0.05, separation: 8 });
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const peakId = useRef(newRequestId());
  const procId = useRef(newRequestId());

  const processed = preview ? { x: preview.x, y: preview.processed } : procSaved.data ? { x: procSaved.data.x, y: procSaved.data.y } : null;
  const showView: 'raw' | 'processed' = view === 'processed' && processed ? 'processed' : 'raw';
  const peakObs = current?.observations.filter((o) => o.kind === 'peak') ?? [];
  const processingBody = (): ProcessingParams => ({
    baseline: params.method === 'polynomial' ? { method: 'polynomial', order: params.order, iterations: params.iterations } : { method: 'none' },
    peaks: { method: 'find_peaks', prominence_fraction: params.prominence, min_separation_cm1: params.separation },
  });
  const choose = (id: string) => { setItem(id); setPreview(null); setProcFile(null); setPendingPeak(null); setView('raw'); setMsg(null); };
  const runProcessing = async (save: boolean) => {
    if (!runKey || !current) return;
    const r = await portalApi.processRaman(runKey, { evidence_id: current.id, processing: processingBody(), save, request_id: save ? procId.current : undefined });
    if (!r.ok) { setMsg({ ok: false, text: r.error.error }); return; }
    setPreview(r.data); setView('processed');
    if (save) { procId.current = newRequestId(); setProcFile(r.data.file ?? null); setPreview(null); reload(); setMsg({ ok: true, text: 'Processed result saved beside the raw spectrum, with its method and parameters.' }); }
    else setMsg({ ok: true, text: 'Processing preview — nothing is saved yet.' });
  };
  const addPeak = async (cm1: number, intensity: number, origin: 'manual' | 'algorithm_suggestion') => {
    if (!runKey || !current) return;
    const r = await portalApi.addObservation(runKey, { request_id: origin === 'manual' ? peakId.current : newRequestId(), evidence_id: current.id, kind: 'peak', position_cm1: cm1, intensity, view: showView, origin,
      processing_file: showView === 'processed' ? current.processing.find((p) => p.file === procFile)?.file : undefined });
    if (!r.ok) { setMsg({ ok: false, text: r.error.error }); return; }
    if (origin === 'manual') { peakId.current = newRequestId(); setPendingPeak(null); }
    reload();
  };
  const review = async (o: EvidenceObservation, status: 'confirmed' | 'rejected', assignment?: string) => {
    if (!runKey) return 'No run selected.';
    const r = await portalApi.reviewObservation(runKey, o.id, { status, assignment });
    if (!r.ok) return r.error.error;
    reload();
    return null;
  };

  return (
    <Stack gap="sm" data-testid="run-raman-evidence">
      <Title order={4}>Run evidence — saved spectra</Title>
      <Text size="sm" c="dimmed">Spectra saved with a run open from its record, with or without the spectrometer connected.</Text>
      <Group align="flex-end" gap="sm" wrap="wrap">
        <RunPicker rows={rows} value={runKey} onChange={setRun} />
        {runKey && (
          <NativeSelect label="Spectrum" data-testid="spectrum-select" value={current?.id ?? ''} onChange={(e) => choose(e.currentTarget.value)} disabled={spectra.length === 0}
            data={spectra.length ? spectra.map((s, i) => ({ value: s.id, label: `Spectrum ${i + 1} — ${s.acquired_utc ? fmtTs(s.acquired_utc) : s.imported_utc ? `imported ${fmtTs(s.imported_utc)}` : s.file}` })) : [{ value: '', label: 'No saved spectra' }]} />
        )}
        {runKey && <Button variant="light" onClick={() => setImporting(true)} disabled={!canWrite} title={canWrite ? undefined : readOnlyHint} data-testid="raman-import-open">Import LabSpec export</Button>}
      </Group>
      {msg && <Alert color={msg.ok ? 'green' : 'orange'} variant="light" data-testid="raman-message">{msg.text}</Alert>}
      {error && <Alert color="red" variant="light">{error}</Alert>}
      {!runKey && <Text size="sm" c="dimmed" data-testid="raman-pick-run">Choose a saved run to review its Raman spectra.</Text>}
      {runKey && !loading && !error && spectra.length === 0 && <Alert color="gray" variant="light" data-testid="raman-none">No saved spectra for this run yet. Import a LabSpec text export to review it.</Alert>}
      {runKey && current && (
        <Grid>
          <Grid.Col span={{ base: 12, md: 8 }}>
            <Card withBorder p="sm">
              <Group justify="space-between" mb={6}>
                <SegmentedControl size="xs" value={showView} onChange={(v) => setView(v as 'raw' | 'processed')} data-testid="raman-view"
                  data={[{ value: 'raw', label: 'Raw' }, { value: 'processed', label: 'Processed', disabled: !processed }]} />
                <Checkbox size="xs" label="Reference bands" checked={reference} onChange={(e) => setReference(e.currentTarget.checked)} data-testid="raman-reference" />
              </Group>
              {raw.loading ? <Text size="sm" c="dimmed">Loading the spectrum…</Text> : !raw.data ? <Alert color="yellow" variant="light">The spectrum file could not be read.</Alert> : (
                <SpectrumView raw={{ x: raw.data.x, y: raw.data.y }} processed={processed} view={showView} markers={peakObs} showReference={reference}
                  suggestions={preview?.suggested_peaks} onPick={canWrite ? (cm1, y) => setPendingPeak({ cm1, y }) : undefined} />
              )}
              <Text size="xs" c="dimmed">Raman shift in cm⁻¹. {raw.data ? `${raw.data.x.length} points.` : ''}{canWrite ? ' Click the plot to place a peak marker.' : ''}</Text>
              {pendingPeak && (
                <Group gap="xs" mt={6} data-testid="peak-pending">
                  <Text size="sm">Peak marker at {pendingPeak.cm1.toFixed(1)} cm⁻¹ ({showView} view)</Text>
                  <Button size="xs" onClick={() => void addPeak(pendingPeak.cm1, pendingPeak.y, 'manual')} data-testid="peak-save">Save marker</Button>
                  <Button size="xs" variant="subtle" onClick={() => setPendingPeak(null)}>Cancel</Button>
                </Group>
              )}
            </Card>
          </Grid.Col>
          <Grid.Col span={{ base: 12, md: 4 }}>
            <Card withBorder p="sm" data-testid="raman-side">
              <Stack gap={4}>
                <Text size="sm">Run ID: <Text span fw={600}>{current.run_id ?? runKey}</Text></Text>
                <Text size="sm" data-testid="raman-acquired">Acquisition time: {current.acquired_utc ? `${fmtTs(current.acquired_utc)} (${(current.acquisition_timestamp_source ?? '').replace(/_/g, ' ')})` : 'not recorded'}</Text>
                {current.header_acquired_text && <Text size="xs" c="dimmed">File header says: {current.header_acquired_text} (time zone unknown)</Text>}
                <Text size="xs" c="dimmed">Saved to this run: {current.imported_utc ? fmtTs(current.imported_utc) : current.captured_utc ? fmtTs(current.captured_utc) : 'not recorded'}</Text>
                <Text size="sm" data-testid="raman-location-shown">Sample location: {current.sample_location ?? 'not recorded'}</Text>
                <Group gap={6}>
                  <Badge size="xs" variant="light" color={current.alignment ? 'green' : 'gray'}>{current.alignment ? `Aligned (${current.alignment.offset_s} s)` : 'Time alignment unknown'}</Badge>
                  {current.chart_link && <Anchor component={Link} to={current.chart_link} size="xs" data-testid="raman-chart-link">Open chart interval</Anchor>}
                </Group>
                <Anchor component={Link} to={current.open_link} size="xs" data-testid="raman-portal-link">Open in the Experimental Portal</Anchor>
                {current.instrument_metadata && (
                  <details><summary><Text span size="xs">Instrument metadata (as in the file)</Text></summary>
                    {Object.entries(current.instrument_metadata).map(([k, v]) => <Text key={k} size="xs">{k}: {v}</Text>)}</details>
                )}
              </Stack>
            </Card>
            <Card withBorder p="sm" mt="sm" data-testid="raman-processing">
              <Title order={6} mb={6}>Basic processing</Title>
              <Stack gap={6}>
                <NativeSelect size="xs" label="Baseline" value={params.method} onChange={(e) => setParams({ ...params, method: e.currentTarget.value as 'none' | 'polynomial' })} data={[{ value: 'polynomial', label: 'Polynomial subtraction' }, { value: 'none', label: 'None' }]} data-testid="proc-method" />
                {params.method === 'polynomial' && <Group grow><NumberInput size="xs" label="Order" min={1} max={6} value={params.order} onChange={(v) => setParams({ ...params, order: Number(v) || 1 })} data-testid="proc-order" /><NumberInput size="xs" label="Iterations" min={1} max={200} value={params.iterations} onChange={(v) => setParams({ ...params, iterations: Number(v) || 1 })} /></Group>}
                <Group grow><NumberInput size="xs" label="Peak prominence (fraction)" min={0.01} max={1} step={0.01} decimalScale={2} value={params.prominence} onChange={(v) => setParams({ ...params, prominence: Number(v) || 0.05 })} /><NumberInput size="xs" label="Min separation (cm⁻¹)" min={1} value={params.separation} onChange={(v) => setParams({ ...params, separation: Number(v) || 8 })} /></Group>
                <Group gap="xs"><Button size="xs" variant="light" onClick={() => void runProcessing(false)} data-testid="proc-preview">Preview</Button><Button size="xs" onClick={() => void runProcessing(true)} disabled={!canWrite} data-testid="proc-save">Save processed result</Button></Group>
                {preview && preview.suggested_peaks.length > 0 && (
                  <Stack gap={2} data-testid="proc-suggestions"><Text size="xs" fw={600}>Suggested peaks (not identifications)</Text>
                    {preview.suggested_peaks.map((p) => <Group key={p.position_cm1} gap={6}><Text size="xs">{p.position_cm1.toFixed(1)} cm⁻¹</Text><Button size="compact-xs" variant="subtle" disabled={!canWrite} onClick={() => void addPeak(p.position_cm1, p.intensity, 'algorithm_suggestion')}>Keep as suggestion</Button></Group>)}</Stack>
                )}
                {current.processing.length > 0 && (
                  <Stack gap={2} data-testid="proc-history"><Text size="xs" fw={600}>Processing history</Text>
                    {current.processing.map((p) => (
                      <Group key={p.id} gap={6} wrap="nowrap"><Anchor size="xs" component="button" onClick={() => { setProcFile(p.file); setPreview(null); setView('processed'); }} data-testid="proc-history-item">{p.method} — {p.created_utc ? fmtTs(p.created_utc) : ''}</Anchor>{p.actor && <Text size="xs" c="dimmed">{p.actor}</Text>}</Group>
                    ))}</Stack>
                )}
                <Code block fz={10}>{JSON.stringify(processingBody())}</Code>
              </Stack>
            </Card>
            <Card withBorder p="sm" mt="sm" data-testid="raman-peaks">
              <Title order={6} mb={6}>Peak markers</Title>
              <Text size="xs" c="dimmed" mb={4}>Only a marker you confirm with an assignment is an identification.</Text>
              <Stack gap={6}>{peakObs.length === 0 ? <Text size="xs" c="dimmed">No markers yet.</Text> : peakObs.map((o) => <PeakRow key={o.id} o={o} canWrite={canWrite} onReview={review} />)}</Stack>
            </Card>
          </Grid.Col>
        </Grid>
      )}
      {runKey && importing && <RamanImportModal runKey={runKey} run={rows?.find((r) => r.key === runKey) ?? null} onClose={() => setImporting(false)} onSaved={(e) => { setImporting(false); setItem(e.id); reload(); setMsg({ ok: true, text: 'Spectrum saved to this run.' }); }} />}
    </Stack>
  );
}
