/** Hydrate Growth, Run Analysis: choose a run's saved front marks, review the candidate onset, plot position along the capillary axis against
 *  elapsed time, select an interval, fit a rate. A physical rate (µm/s) appears only with a declared shared spatial reference, a verified pixel
 *  scale and acquisition timestamps; otherwise positions stay in pixels. Reads saved evidence only; never contacts an instrument. */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Alert, Anchor, Badge, Button, Card, Checkbox, Grid, Group, NativeSelect, SegmentedControl, Stack, Table, Text, TextInput, Title } from '@mantine/core';
import { useAuth } from '../../hooks/auth';
import { useRunEvidence, useEvidenceRunChoice } from '../../hooks/useRunEvidence';
import { portalApi } from '../../utils/portalApi';
import { buildInputs, describeRate, sameInputs } from '../../utils/frontAnalysis';
import { newRequestId } from '../../utils/evidenceMarks';
import type { FrontResult, PortalEvidence, PortalRow, SavedFrontAnalysis } from '../../types/portal';
import { fmtTs } from '../portal/format';
import { FrameViewer, type PendingMark } from '../evidence/FrameViewer';
import { RunPicker } from '../evidence/RunPicker';
import { FrontChart } from './FrontChart';
import { AnnotatedFrames } from './AnnotatedFrames';
import { ConditionsCard } from './ConditionsCard';
import { FrontEligibility } from './FrontEligibility';

type Axis = { origin: { x_px: number; y_px: number }; through: { x_px: number; y_px: number } } | null;
type Computed = { sig: string; result: FrontResult | null; error: string | null };

/** The run named in the address, else the run in focus. Each run gets its own state, so no choice carries over to another run. */
export function RunAnalysis({ defaultRun = null }: { defaultRun?: string | null }) {
  const { runKey: named, rows, setRun } = useEvidenceRunChoice();
  const runKey = named ?? defaultRun;
  return <RunAnalysisOf key={runKey ?? ''} runKey={runKey} rows={rows} setRun={setRun} />;
}

function RunAnalysisOf({ runKey, rows, setRun }: { runKey: string | null; rows: PortalRow[] | null; setRun: (key: string | null) => void }) {
  const { canWrite, readOnlyHint } = useAuth();
  const [sp, setSp] = useSearchParams();
  const { items, error } = useRunEvidence(runKey);
  const [included, setIncluded] = useState<ReadonlySet<number> | null>(null);       // null = every front mark
  const [onsetId, setOnsetId] = useState<number | null>(null);
  const [axis, setAxis] = useState<Axis>(null);
  const [axisMode, setAxisMode] = useState<'default' | 'define'>('default');
  const [axisPick, setAxisPick] = useState<PendingMark | null>(null);
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [shared, setShared] = useState(false);
  const [note, setNote] = useState('');
  const [computed, setComputed] = useState<Computed | null>(null);
  const [saved, setSaved] = useState<{ key: string; list: SavedFrontAnalysis[] } | null>(null);
  const [savedTick, setSavedTick] = useState(0);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const reqId = useRef(newRequestId());
  const wantAnalysis = sp.get('analysis');
  const appliedFor = useRef<string | null>(null);
  const [openId, setOpenId] = useState<number | null>(null);                          // the saved analysis the inputs came from
  const [frameId, setFrameId] = useState<string | null>(null);

  const frames = useMemo(() => (items ?? []).filter((e) => e.kind === 'image' && e.dimensions), [items]);
  const byId = useMemo(() => new Map(frames.map((f) => [f.id, f])), [frames]);
  const fronts = useMemo(() => frames.flatMap((f) => f.observations.filter((o) => o.kind === 'front_position').map((o) => ({ o, f })))
    .sort((a, b) => (a.f.acquired_utc ? Date.parse(a.f.acquired_utc) : Infinity) - (b.f.acquired_utc ? Date.parse(b.f.acquired_utc) : Infinity) || a.o.id - b.o.id), [frames]);
  const onsets = useMemo(() => frames.flatMap((f) => f.observations.filter((o) => o.kind === 'candidate_onset').map((o) => ({ o, f }))), [frames]);
  const markIds = useMemo(() => fronts.map((x) => x.o.id), [fronts]);

  const excluded = useMemo<ReadonlySet<number>>(() => (included === null ? new Set<number>() : new Set(markIds.filter((id) => !included.has(id)))), [included, markIds]);
  const inputs = useMemo(() => buildInputs({ excluded, allMarkIds: markIds, onsetId, axis, from, to, shared, note }), [excluded, markIds, onsetId, axis, from, to, shared, note]);
  const sig = runKey ? JSON.stringify([runKey, inputs.mark_ids, inputs.onset_mark_id, inputs.axis, inputs.interval, inputs.shared_reference]) : '';

  useEffect(() => {
    if (!runKey || inputs.mark_ids.length < 2) return;
    let alive = true;
    const { note: _n, ...body } = inputs;
    void portalApi.computeFront(runKey, body).then((r) => { if (alive) setComputed({ sig, result: r.ok ? r.data.result : null, error: r.ok ? null : r.error.error }); });
    return () => { alive = false; };
  }, [runKey, sig, inputs]);

  useEffect(() => {
    if (!runKey) return;
    let alive = true;
    void portalApi.frontAnalyses(runKey).then((r) => {
      if (!alive || !r.ok) return;
      setSaved({ key: runKey, list: r.data.analyses });
      // the analysis the address names, else (on opening the run) its newest saved one
      const named = wantAnalysis ? r.data.analyses.find((a) => String(a.id) === wantAnalysis) : undefined;
      const want = named ?? (appliedFor.current === null ? r.data.analyses.at(-1) : undefined);
      if (want && appliedFor.current !== `${runKey}|${want.id}`) { appliedFor.current = `${runKey}|${want.id}`; apply(want); }
    });
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runKey, savedTick, wantAnalysis]);

  const apply = (a: SavedFrontAnalysis) => {
    setOpenId(a.id);
    setIncluded(new Set(a.inputs.mark_ids));
    setOnsetId(a.inputs.onset_mark_id); setAxis(a.inputs.axis); setAxisMode(a.inputs.axis ? 'define' : 'default'); setShared(a.inputs.shared_reference);
    setFrom(a.inputs.interval?.t_from_s !== undefined ? String(a.inputs.interval.t_from_s) : ''); setTo(a.inputs.interval?.t_to_s !== undefined ? String(a.inputs.interval.t_to_s) : '');
    setNote(a.inputs.note ?? '');
  };

  const current = computed && computed.sig === sig ? computed : null;
  const result = current?.result ?? null;
  const rate = result ? describeRate(result.fit, result.physical) : null;
  const physical = !!result?.physical?.available;
  const scaleUm = physical ? (result?.physical?.um_per_px ?? null) : null;
  const savedList = saved && saved.key === runKey ? saved.list : [];
  const opened = savedList.find((a) => a.id === openId) ?? null;
  const unchanged = !!opened && sameInputs(inputs, opened.inputs);
  const markedFrames = useMemo(() => [...new Map(fronts.map((x) => [x.f.id, x.f])).values()], [fronts]);

  const toggle = (id: number) => setIncluded((cur) => { const n = new Set(cur ?? markIds); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  const save = async () => {
    if (!runKey) return;
    const r = await portalApi.saveFront(runKey, { ...inputs, request_id: reqId.current });
    if (!r.ok) { setMsg({ ok: false, text: r.error.error }); return; }
    reqId.current = newRequestId(); setOpenId(r.data.analysis.id);
    const p = new URLSearchParams(sp); p.set('analysis', String(r.data.analysis.id)); appliedFor.current = `${runKey}|${r.data.analysis.id}`; setSp(p, { replace: true });
    setSavedTick((t) => t + 1); setMsg({ ok: true, text: `Analysis ${r.data.analysis.id} saved with this run and included in its package.` });
  };
  const openSaved = (a: SavedFrontAnalysis) => { const p = new URLSearchParams(sp); p.set('analysis', String(a.id)); appliedFor.current = `${runKey}|${a.id}`; setSp(p, { replace: true }); apply(a); setMsg(null); };
  const axisFrame: PortalEvidence | null = (fronts.find((x) => !excluded.has(x.o.id)) ?? fronts[0])?.f ?? null;
  const placeAxis = useCallback((p: PendingMark) => {
    if (!axisPick) { setAxisPick(p); setAxis(null); return; }
    setAxis({ origin: { x_px: axisPick.x, y_px: axisPick.y }, through: { x_px: p.x, y_px: p.y } }); setAxisPick(null);
  }, [axisPick]);

  const label = (f: PortalEvidence) => `${f.acquired_utc ? fmtTs(f.acquired_utc) : 'no acquisition time'} — ${f.original_filename ?? f.file}`;
  return (
    <Stack gap="md" data-testid="run-analysis">
      <Text size="sm" c="dimmed">Measure how fast a hydrate front moved from the front marks saved on a run's images. Positions are measured along the capillary axis; a physical rate needs a verified pixel scale and acquisition times.</Text>
      <Group align="flex-end"><RunPicker rows={rows} value={runKey} onChange={setRun} />
        {runKey && <Anchor component={Link} to={`/raman-microscope?section=microscope&run=${encodeURIComponent(runKey)}`} size="sm" data-testid="ra-open-imaging">Mark more frames in Raman & Microscope</Anchor>}</Group>
      {error && <Alert color="red" variant="light">{error}</Alert>}
      {!runKey && <Text size="sm" c="dimmed" data-testid="ra-pick-run">Choose a saved run to analyse its front marks.</Text>}
      {runKey && items && fronts.length === 0 && <Alert color="gray" variant="light" data-testid="ra-none">This run has no front-position marks yet. Mark the front on at least three saved frames in Raman & Microscope.</Alert>}
      {runKey && fronts.length > 0 && (
        <Grid>
          <Grid.Col span={{ base: 12, md: 7 }}>
            {opened && <Text size="xs" mb={4} c={unchanged ? 'dimmed' : 'orange.8'} data-testid="ra-showing">{unchanged ? `Showing saved analysis #${opened.id} (${fmtTs(opened.created_utc)}).` : `Changed since saved analysis #${opened.id}; these changes are not saved.`}</Text>}
            <Card withBorder p="sm" data-testid="ra-chart-card">
              {!result ? <Text size="sm" c="dimmed" data-testid="ra-no-result">{inputs.mark_ids.length < 2 ? 'Include at least two front marks.' : current?.error ?? 'Computing…'}</Text> : (
                <FrontChart points={result.points} physical={physical} slopePxS={result.fit?.available ? (result.fit.v_px_s ?? null) : null} interceptPx={result.fit?.available ? (result.fit.intercept_px ?? null) : null}
                  scaleUm={scaleUm} interval={{ from: result.interval.t_from_s, to: result.interval.t_to_s }} picked={frameId} onPick={setFrameId} />
              )}
              {current?.error && <Alert color="orange" variant="light" mt="xs" data-testid="ra-error">{current.error}</Alert>}
            </Card>
            {rate && (
              <Card withBorder p="sm" mt="sm" data-testid="ra-rate-card" data-physical={rate.physical ? 'yes' : 'no'}>
                <Title order={5}>Propagation rate</Title>
                <Text size="xl" fw={700} data-testid="ra-rate">{rate.headline}</Text>
                {rate.detail.map((d) => <Text key={d} size="xs" c={rate.physical ? 'dimmed' : 'orange'} data-testid="ra-rate-detail">{d}</Text>)}
                {result?.fit?.available && <Text size="xs" c="dimmed" data-testid="ra-fit-facts">n = {result.fit.n} points · interval {result.interval.t_from_s?.toFixed(1)}–{result.interval.t_to_s?.toFixed(1)} s · R² {result.fit.r2?.toFixed(4)} · residual RMS {physical && scaleUm ? `${((result.fit.resid_rms_px ?? 0) * scaleUm).toFixed(2)} µm` : `${result.fit.resid_rms_px?.toFixed(2)} px`} · slope sign = along the axis away from its origin</Text>}
                <Text size="xs" c="dimmed">Optical front position is not a chemical identification; confirm hydrate by Raman.</Text>
              </Card>
            )}
            <FrontEligibility runKey={runKey} refresh={savedTick} shownId={unchanged ? opened.id : null} />
            <AnnotatedFrames runKey={runKey} frames={markedFrames} result={result} picked={frameId} onPick={setFrameId} />
            {opened && unchanged && <ConditionsCard c={opened.conditions} />}
          </Grid.Col>
          <Grid.Col span={{ base: 12, md: 5 }}>
            <Card withBorder p="sm" data-testid="ra-sequence">
              <Title order={6} mb={6}>Image sequence — front marks</Title>
              <Table fz="xs" verticalSpacing={2}><Table.Tbody>
                {fronts.map(({ o, f }) => {
                  const pt = result?.points.find((p) => p.observation_id === o.id);
                  return (
                    <Table.Tr key={o.id} data-testid="ra-mark-row" data-excluded={excluded.has(o.id) ? 'yes' : 'no'}>
                      <Table.Td><Checkbox size="xs" checked={!excluded.has(o.id)} onChange={() => toggle(o.id)} aria-label={`Include ${label(f)}`} data-testid="ra-include" /></Table.Td>
                      <Table.Td>{label(f)}<br /><Text span size="xs" c="dimmed">x {o.data.x_px} px, y {o.data.y_px} px · {f.calibration ? `${f.calibration.um_per_px} µm/px` : 'no verified scale'}</Text></Table.Td>
                      <Table.Td>{pt?.exclusion_reason ? <Badge size="xs" color="gray" variant="light" data-testid="ra-excl">{pt.exclusion_reason}</Badge> : null}
                        <Anchor component={Link} to={`/raman-microscope?section=microscope&run=${encodeURIComponent(runKey)}&item=${encodeURIComponent(f.id)}`} size="xs">frame</Anchor></Table.Td>
                    </Table.Tr>
                  );
                })}
              </Table.Tbody></Table>
            </Card>
            <Card withBorder p="sm" mt="sm" data-testid="ra-onset">
              <Title order={6} mb={6}>Candidate onset</Title>
              <NativeSelect size="xs" value={onsetId === null ? '' : String(onsetId)} onChange={(e) => setOnsetId(e.currentTarget.value ? Number(e.currentTarget.value) : null)} data-testid="ra-onset-select"
                data={[{ value: '', label: 'None — time zero is the first included frame' }, ...onsets.map(({ o, f }) => ({ value: String(o.id), label: `${label(f)} (x ${o.data.x_px}, y ${o.data.y_px} px)` }))]} />
              {result && <Text size="xs" c="dimmed" mt={4} data-testid="ra-time-zero">Time zero: {result.time_zero.source === 'candidate_onset' ? 'candidate onset frame' : result.time_zero.source === 'first_included_frame' ? 'first included frame' : result.time_zero.reason}{result.time_zero.acquired_utc ? ` (${fmtTs(result.time_zero.acquired_utc)})` : ''}</Text>}
              {onsetId !== null && (() => { const x = onsets.find((q) => q.o.id === onsetId); return x ? <Anchor component={Link} to={`/raman-microscope?section=microscope&run=${encodeURIComponent(runKey)}&item=${encodeURIComponent(x.f.id)}`} size="xs" data-testid="ra-onset-review">Review this onset on its frame</Anchor> : null; })()}
            </Card>
            <Card withBorder p="sm" mt="sm" data-testid="ra-settings">
              <Title order={6} mb={6}>Axis, reference and interval</Title>
              <SegmentedControl size="xs" value={axisMode} onChange={(v) => { setAxisMode(v as 'default' | 'define'); if (v === 'default') { setAxis(null); setAxisPick(null); } }} data-testid="ra-axis-mode"
                data={[{ value: 'default', label: 'Image x axis' }, { value: 'define', label: 'Define capillary axis' }]} />
              {axisMode === 'define' && axisFrame?.dimensions && (
                <Stack gap={4} mt={6} data-testid="ra-axis-define">
                  <Text size="xs" c="dimmed">Click the axis origin, then a second point along the capillary.{axis ? ` Axis set: (${axis.origin.x_px.toFixed(0)}, ${axis.origin.y_px.toFixed(0)}) → (${axis.through.x_px.toFixed(0)}, ${axis.through.y_px.toFixed(0)}) px.` : axisPick ? ' Now click the second point.' : ''}</Text>
                  <FrameViewer src={portalApi.evidenceUrl(runKey, axisFrame.file)} alt="Axis definition frame" width={axisFrame.dimensions.width_px} height={axisFrame.dimensions.height_px} calibration={null} observations={[]} pending={axisPick} onPlace={placeAxis} />
                </Stack>
              )}
              <Checkbox mt={8} size="xs" checked={shared} onChange={(e) => setShared(e.currentTarget.checked)} data-testid="ra-shared"
                label="These frames share one spatial reference (same field of view and axis origin; camera and stage did not move)" />
              <Group grow mt={6}>
                <TextInput size="xs" label="Fit from (s)" placeholder={result?.interval.t_from_s != null ? result.interval.t_from_s.toFixed(1) : 'auto'} value={from} onChange={(e) => setFrom(e.currentTarget.value)} data-testid="ra-from" />
                <TextInput size="xs" label="Fit to (s)" placeholder={result?.interval.t_to_s != null ? result.interval.t_to_s.toFixed(1) : 'auto'} value={to} onChange={(e) => setTo(e.currentTarget.value)} data-testid="ra-to" />
              </Group>
              <TextInput size="xs" mt={6} label="Note (optional)" value={note} onChange={(e) => setNote(e.currentTarget.value)} />
              <Group mt={8}><Button size="xs" onClick={() => void save()} disabled={!canWrite || !result?.fit?.available} title={canWrite ? undefined : readOnlyHint} data-testid="ra-save">Save analysis to this run</Button></Group>
              {msg && <Alert mt={6} color={msg.ok ? 'green' : 'orange'} variant="light" data-testid="ra-message">{msg.text}</Alert>}
            </Card>
            {savedList.length > 0 && (
              <Card withBorder p="sm" mt="sm" data-testid="ra-saved">
                <Title order={6} mb={4}>Saved analyses</Title>
                {savedList.map((a) => (
                  <Group key={a.id} gap={6} wrap="nowrap"><Anchor size="xs" component="button" onClick={() => openSaved(a)} data-testid="ra-saved-item">#{a.id} — {fmtTs(a.created_utc)}</Anchor>
                    <Text size="xs" c="dimmed">{a.result.physical?.available ? `${a.result.physical.v_um_s?.toFixed(2)} µm/s` : a.result.fit?.available ? `${a.result.fit.v_px_s?.toFixed(3)} px/s` : 'no rate'}{a.actor ? ` · ${a.actor}` : ''}</Text></Group>
                ))}
              </Card>
            )}
          </Grid.Col>
        </Grid>
      )}
      {runKey && byId.size === 0 && items && <Text size="xs" c="dimmed">No saved frames for this run.</Text>}
    </Stack>
  );
}
