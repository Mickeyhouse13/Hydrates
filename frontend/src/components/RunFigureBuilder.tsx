/** My Run Figures: pick series (run + recorded channel) and say how they line up in time: either each run on its own axis, or
 *  every run aligned on a NAMED EVENT of its own (run start, a protocol step, stability-zone entry, the reviewed onset, ...), plus a
 *  stated offset. Runs are shown by serial number (MH100-YYYYMMDD-HHMMSSZ-NNNN). The spec is the figure's recipe: saved with a run,
 *  it is re-rendered from the saved run records on reopen with a check that its data still matches, and the figure, its data and
 *  its recipe export together as one ZIP. The recipe also keeps each run's review revision, fit windows, filters and rule versions, and
 *  reopening says which of those changed. Front positions come from a run's saved front analysis and are drawn as points. */
import { useCallback, useEffect, useState } from 'react';
import { Alert, Badge, Button, Card, Group, NativeSelect, NumberInput, Stack, Text, TextInput } from '@mantine/core';
import { portalApi } from '../utils/portalApi';
import { MultiSeriesChart } from './MultiSeriesChart';
import type { FigureEvents, FigureProvenance, FigureSpec, PortalRow, RenderedFigure, SavedFigure } from '../types/portal';

const rid = () => (crypto.randomUUID ? crypto.randomUUID() : `r-${Date.now()}-${Math.random()}`);
interface Row { run: string | null; field: string | null; offset: number | string; from: number | string; to: number | string; label: string }
const blank = (run: string | null = null): Row => ({ run, field: null, offset: 0, from: '', to: '', label: '' });
const NO_EVENT = '';
const badRange = (r: Row) => r.from !== '' && r.to !== '' && Number(r.to) <= Number(r.from);

function toChart(f: RenderedFigure) {
  return { fig_id: 'run', title: f.title ?? 'Run figure', x_label: f.x_label, y_label: f.unit, notes: [],
    series: f.series.map((s) => ({ name: s.label ?? s.run_serial ?? s.run_id, x: s.t_aligned_s, y: s.values, style: s.fit ? 'points' as const : 'line' as const })) };
}

/** The review and fit behind each run of the figure, in the words the recipe keeps. */
function RestsOn({ p }: { p: FigureProvenance }) {
  return (
    <Stack gap={0} data-testid="rf-provenance">
      <Text size="xs" fw={600}>What this figure rests on (kept in the recipe)</Text>
      {p.runs.map((r) => (
        <Text key={r.run_id} size="xs" c="dimmed">{r.run_serial ?? r.run_id}: {r.reviews.map((v) => `${v.outcome} ${v.reviewed ? `${(v.verdict ?? '').replace(/_/g, ' ')} (review revision ${v.revision ?? 'not numbered'}, ${v.evidence?.length ?? 0} evidence links)` : 'not reviewed'}`).join('; ')}
          {r.front_fits.map((f) => ` · front fit #${f.analysis_id}: ${f.v_um_s.toFixed(2)} ± ${f.sigma_total_um_s.toFixed(2)} µm/s over ${f.window_on_figure_s ? `${f.window_on_figure_s[0].toFixed(1)} to ${f.window_on_figure_s[1].toFixed(1)} s on this axis` : 'an unknown window'}, ${f.n_points} points, ${r.eligibility.results.front_propagation_rate?.status === 'eligible' ? 'eligible' : 'not eligible as a rate'}`).join('')}</Text>
      ))}
      <Text size="xs" c="dimmed">Rules: {p.versions.eligibility_rule}, Run Review {p.versions.run_review_rule}. Nothing smoothed or interpolated.</Text>
    </Stack>
  );
}

export function RunFigureBuilder({ runKey }: { runKey: string | null }) {
  const [runs, setRuns] = useState<PortalRow[]>([]);
  const [fields, setFields] = useState<{ field: string; label: string; unit: string; lab_controller?: boolean; analysis?: boolean }[]>([]);
  const [rows, setRows] = useState<Row[]>([blank(runKey)]);
  const [title, setTitle] = useState('');
  const [align, setAlign] = useState<string>(NO_EVENT);
  const [loadedEvents, setLoadedEvents] = useState<{ key: string; data: FigureEvents } | null>(null);
  const [fig, setFig] = useState<RenderedFigure | null>(null);
  const [saved, setSaved] = useState<SavedFigure[]>([]);
  const [reopened, setReopened] = useState<{ id: number; fig: RenderedFigure | null; matches: boolean | null; error: string | null; changes: string[]; recorded: boolean } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [prov, setProv] = useState<FigureProvenance | null>(null);

  useEffect(() => {
    void portalApi.list().then((r) => { if (r.ok) setRuns(r.data.runs); });
    void portalApi.figureFields().then((r) => { if (r.ok) setFields(r.data.fields); });
  }, []);
  const chosen = [...new Set(rows.map((r) => r.run).filter((r): r is string => !!r))];
  const chosenKey = chosen.join(',');
  useEffect(() => {
    if (!chosenKey) return;
    let alive = true;
    void portalApi.figureEvents(chosenKey.split(',')).then((r) => { if (alive && r.ok && Array.isArray(r.data?.common)) setLoadedEvents({ key: chosenKey, data: r.data }); });
    return () => { alive = false; };
  }, [chosenKey]);
  const events = loadedEvents && loadedEvents.key === chosenKey ? loadedEvents.data : null;     // only for the runs chosen now
  // the figure belongs to the open run, or else to the run of its first series
  const anchor = runKey ?? rows[0]?.run ?? null;
  const reload = useCallback(() => { if (anchor) void portalApi.figures(anchor).then((r) => { if (r.ok) setSaved(r.data.figures); }); }, [anchor]);
  useEffect(() => { reload(); }, [reload]);

  const upd = (i: number, p: Partial<Row>) => setRows((rs) => rs.map((r, j) => (j === i ? { ...r, ...p } : r)));
  const alignOk = align === NO_EVENT || (events?.common ?? []).includes(align);
  const spec = (): FigureSpec | null => {
    if (rows.some((r) => !r.run || !r.field || r.offset === '' || badRange(r)) || !alignOk) return null;
    return { title: title || null, align_event: align || null,
      series: rows.map((r) => ({ run: r.run as string, field: r.field as string, offset_s: Number(r.offset), label: r.label || undefined,
        t_from_s: r.from === '' ? null : Number(r.from), t_to_s: r.to === '' ? null : Number(r.to) })) };
  };
  const preview = async () => {
    const sp = spec();
    if (!sp || !anchor) return;
    setErr(null);
    const r = await portalApi.previewFigure(anchor, sp);
    if (!r.ok) { setFig(null); setErr(r.error.error); } else { setFig(r.data.figure); setProv(r.data.provenance ?? null); }
  };
  const save = async () => {
    const sp = spec();
    if (!sp || !anchor) return;
    setErr(null);
    const r = await portalApi.saveFigure(anchor, sp, rid());
    if (!r.ok) setErr(r.error.error); else reload();
  };
  const reopen = async (id: number) => {
    if (!anchor) return;
    const r = await portalApi.reopenFigure(anchor, id);
    if (r.ok) setReopened({ id, fig: r.data.rendered, matches: r.data.matches_saved ?? null, error: r.data.error ?? null, changes: r.data.changes ?? [], recorded: r.data.provenance_recorded !== false });
  };
  const runOptions = [{ value: '', label: 'Choose a run…' },
    ...runs.map((r) => ({ value: r.key, label: `${r.serial ?? r.key} · ${r.title}` }))];
  const fieldOptions = [{ value: '', label: 'Choose a channel…' },
    ...fields.map((f) => ({ value: f.field, label: `${f.label} (${f.unit})${f.lab_controller || f.analysis ? '' : ' · imported/simulated runs'}` }))];
  const serialOf = (key: string) => runs.find((r) => r.key === key)?.serial ?? key;
  const lacking = align && events ? events.runs.filter((r) => !r.events.some((e) => e.name === align)) : [];
  const allNames = [...new Set((events?.runs ?? []).flatMap((r) => r.events.map((e) => e.name)))];

  return (
    <Card withBorder p="sm" data-testid="run-figure">
      <Stack gap="sm">
        <Group justify="space-between"><Text fw={600} size="sm">My Run Figures</Text><Badge variant="light" color="teal">recorded data only</Badge></Group>
        <TextInput label="Title" size="xs" value={title} onChange={(e) => setTitle(e.currentTarget.value)} data-testid="rf-title" />
        {rows.map((r, i) => (
          <Group key={i} align="end" gap="xs" wrap="wrap">
            <NativeSelect label="Run" size="xs" w={300} data-testid={`rf-run-${i}`} value={r.run ?? ''} onChange={(e) => upd(i, { run: e.currentTarget.value || null })} data={runOptions} />
            <NativeSelect label="Channel" size="xs" w={300} data-testid={`rf-field-${i}`} value={r.field ?? ''} onChange={(e) => upd(i, { field: e.currentTarget.value || null })} data={fieldOptions} />
            <NumberInput label="Offset (s)" description="stated, not inferred" size="xs" w={120} data-testid={`rf-offset-${i}`} value={r.offset} onChange={(v) => upd(i, { offset: v })} />
            <NumberInput label="Keep from (s)" description="before the offset" placeholder="start" size="xs" w={120} data-testid={`rf-from-${i}`} value={r.from} onChange={(v) => upd(i, { from: v })} />
            <NumberInput label="Keep to (s)" description="before the offset" placeholder="end" size="xs" w={120} data-testid={`rf-to-${i}`} value={r.to} error={badRange(r) ? 'must be after “from”' : undefined} onChange={(v) => upd(i, { to: v })} />
            <TextInput label="Label" size="xs" w={160} placeholder="serial · channel" value={r.label} onChange={(e) => upd(i, { label: e.currentTarget.value })} />
            {rows.length > 1 && <Button size="xs" variant="subtle" color="red" onClick={() => setRows((rs) => rs.filter((_, j) => j !== i))}>Remove</Button>}
          </Group>
        ))}
        <Group align="end" gap="xs">
          <NativeSelect label="Align the runs on" size="xs" w={340} data-testid="rf-align" value={align} onChange={(e) => setAlign(e.currentTarget.value)}
            data={[{ value: NO_EVENT, label: "No event: each run on its own time axis" },
              ...allNames.map((n) => ({ value: n, label: (events?.common ?? []).includes(n) ? n : `${n} (not in every run)`, disabled: !(events?.common ?? []).includes(n) }))]} />
          <Text size="xs" c="dimmed" maw={460}>An event puts t = 0 at that moment of each run's own record, so runs line up on what happened, not on the clock.</Text>
        </Group>
        {align && events && (
          <Stack gap={0} data-testid="rf-event-times">
            {events.runs.map((r) => {
              const e = r.events.find((x) => x.name === align);
              return <Text key={r.run} size="xs" c={e ? 'dimmed' : 'red'}>{r.run_serial ?? r.run}: {e ? `${align} at ${e.utc.slice(0, 19).replace('T', ' ')} UTC (${e.source})` : `has no “${align}”`}</Text>;
            })}
          </Stack>
        )}
        {lacking.length > 0 && <Alert color="yellow" variant="light" p="xs" data-testid="rf-align-missing">Not every run has “{align}”: {lacking.map((r) => r.run_serial ?? r.run).join(', ')}. Choose another event or remove those runs.</Alert>}
        <Group gap="xs">
          <Button size="xs" variant="subtle" disabled={rows.length >= 8} onClick={() => setRows((rs) => [...rs, blank(runKey ?? rows[0]?.run ?? null)])}>Add series</Button>
          <Button size="xs" variant="light" data-testid="rf-preview" disabled={!spec() || !anchor} onClick={() => void preview()}>Preview</Button>
          <Button size="xs" data-testid="rf-save" disabled={!spec() || !anchor} onClick={() => void save()}>
            Save recipe{anchor ? ` with ${serialOf(anchor)}` : ''}
          </Button>
        </Group>
        {err && <Alert color="red" variant="light" data-testid="rf-error">{err}</Alert>}
        {fig && <Stack gap={2} data-testid="rf-preview-chart"><MultiSeriesChart data={toChart(fig)} />
          {fig.series.map((s, i) => <Text key={i} size="xs" c="dimmed">{s.label}: {s.n} points · {s.source_mode} · t = 0 at {s.time_zero} · offset {s.offset_s} s{s.fit ? ` · saved front analysis #${s.fit.analysis_id}` : ''}</Text>)}
          {prov && <RestsOn p={prov} />}</Stack>}
        {saved.length > 0 && <Text size="xs" fw={600}>Saved with {anchor ? serialOf(anchor) : 'this run'}</Text>}
        {saved.map((f) => (
          <Group key={f.id} gap="xs" data-testid="rf-saved">
            <Text size="xs"><b>{f.spec.title ?? `Figure ${f.id}`}</b> · {f.spec.series.length} series · {f.spec.align_event ? `aligned on ${f.spec.align_event}` : 'own time axes'} · {f.n_points} points · {f.sources.map((s) => `${s.run_serial ?? s.run_id} (${s.source_mode})`).join(', ')}</Text>
            <Button size="compact-xs" variant="light" onClick={() => void reopen(f.id)}>Reopen</Button>
            {anchor && <Button size="compact-xs" variant="subtle" component="a" href={portalApi.figureDataUrl(anchor, f.id)} download>Data CSV</Button>}
            {anchor && <Button size="compact-xs" variant="filled" component="a" href={portalApi.figureBundleUrl(anchor, f.id)} download data-testid="rf-bundle">Figure + data + recipe (ZIP)</Button>}
          </Group>
        ))}
        {reopened && (
          <Stack gap={2} data-testid="rf-reopened">
            {reopened.error ? <Alert color="yellow" variant="light">The saved recipe is kept but cannot be re-rendered now: {reopened.error}</Alert>
              : <Text size="xs" data-testid="rf-match">{reopened.matches ? 'Re-rendered from the saved run records: data matches what was saved.' : 'Re-rendered, but the data differs from what was saved.'}</Text>}
            {reopened.changes.length > 0 && <Alert color="yellow" variant="light" p="xs" title="Changed since this figure was saved" data-testid="rf-changes">{reopened.changes.map((c) => <Text key={c} size="xs">{c}</Text>)}</Alert>}
            {!reopened.recorded && <Text size="xs" c="dimmed">Saved before recipes kept review revisions and versions, so changes to those cannot be shown.</Text>}
            {reopened.fig && <MultiSeriesChart data={toChart(reopened.fig)} />}
          </Stack>
        )}
      </Stack>
    </Card>
  );
}
