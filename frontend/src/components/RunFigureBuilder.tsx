/** Figure Studio for saved runs: pick series (run + recorded channel), state each series' time offset explicitly, preview, and save the spec with the
 *  open run. A saved figure is re-rendered from the saved run records on reopen, with a check that its data still matches, and its data exports as CSV. */
import { useCallback, useEffect, useState } from 'react';
import { Alert, Badge, Button, Card, Group, NumberInput, Select, Stack, Text, TextInput } from '@mantine/core';
import { portalApi } from '../utils/portalApi';
import { MultiSeriesChart } from './MultiSeriesChart';
import type { FigureSpec, PortalRow, RenderedFigure, SavedFigure } from '../types/portal';

const rid = () => (crypto.randomUUID ? crypto.randomUUID() : `r-${Date.now()}-${Math.random()}`);
interface Row { run: string | null; field: string | null; offset: number | string; label: string }
const blank = (run: string | null = null): Row => ({ run, field: null, offset: 0, label: '' });

function toChart(f: RenderedFigure) {
  return { fig_id: 'run', title: f.title ?? 'Run figure', x_label: f.x_label, y_label: f.unit, notes: [],
    series: f.series.map((s) => ({ name: s.label ?? s.run_id, x: s.t_aligned_s, y: s.values, style: 'line' as const })) };
}

export function RunFigureBuilder({ runKey }: { runKey: string | null }) {
  const [runs, setRuns] = useState<PortalRow[]>([]);
  const [fields, setFields] = useState<{ field: string; label: string; unit: string }[]>([]);
  const [rows, setRows] = useState<Row[]>([blank(runKey)]);
  const [title, setTitle] = useState('');
  const [fig, setFig] = useState<RenderedFigure | null>(null);
  const [saved, setSaved] = useState<SavedFigure[]>([]);
  const [reopened, setReopened] = useState<{ id: number; fig: RenderedFigure | null; matches: boolean | null; error: string | null } | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    void portalApi.list().then((r) => { if (r.ok) setRuns(r.data.runs); });
    void portalApi.figureFields().then((r) => { if (r.ok) setFields(r.data.fields); });
  }, []);
  const reload = useCallback(() => { if (runKey) void portalApi.figures(runKey).then((r) => { if (r.ok) setSaved(r.data.figures); }); }, [runKey]);
  useEffect(() => { reload(); }, [reload]);

  const upd = (i: number, p: Partial<Row>) => setRows((rs) => rs.map((r, j) => (j === i ? { ...r, ...p } : r)));
  const spec = (): FigureSpec | null => {
    if (rows.some((r) => !r.run || !r.field || r.offset === '')) return null;
    return { title: title || null, series: rows.map((r) => ({ run: r.run as string, field: r.field as string, offset_s: Number(r.offset), label: r.label || undefined })) };
  };
  const anchor = runKey ?? rows[0]?.run ?? null;
  const preview = async () => {
    const sp = spec();
    if (!sp || !anchor) return;
    setErr(null);
    const r = await portalApi.previewFigure(anchor, sp);
    if (!r.ok) { setFig(null); setErr(r.error.error); } else setFig(r.data.figure);
  };
  const save = async () => {
    const sp = spec();
    if (!sp || !runKey) return;
    setErr(null);
    const r = await portalApi.saveFigure(runKey, sp, rid());
    if (!r.ok) setErr(r.error.error); else reload();
  };
  const reopen = async (id: number) => {
    if (!runKey) return;
    const r = await portalApi.reopenFigure(runKey, id);
    if (r.ok) setReopened({ id, fig: r.data.rendered, matches: r.data.matches_saved ?? null, error: r.data.error ?? null });
  };
  const runOptions = runs.map((r) => ({ value: r.key, label: `${r.title} · ${r.key}` }));

  return (
    <Card withBorder p="sm" data-testid="run-figure">
      <Stack gap="sm">
        <Group justify="space-between"><Text fw={600} size="sm">Figure from saved runs</Text><Badge variant="light" color="teal">recorded data only</Badge></Group>
        <TextInput label="Title" size="xs" value={title} onChange={(e) => setTitle(e.currentTarget.value)} />
        {rows.map((r, i) => (
          <Group key={i} align="end" gap="xs" wrap="wrap">
            <Select label="Run" size="xs" w={220} data-testid={`rf-run-${i}`} value={r.run} onChange={(v) => upd(i, { run: v })} data={runOptions} searchable />
            <Select label="Channel" size="xs" w={200} data-testid={`rf-field-${i}`} value={r.field} onChange={(v) => upd(i, { field: v })} data={fields.map((f) => ({ value: f.field, label: `${f.label} (${f.unit})` }))} />
            <NumberInput label="Time offset (s)" description="stated, not inferred" size="xs" w={130} data-testid={`rf-offset-${i}`} value={r.offset} onChange={(v) => upd(i, { offset: v })} />
            <TextInput label="Label" size="xs" w={140} value={r.label} onChange={(e) => upd(i, { label: e.currentTarget.value })} />
            {rows.length > 1 && <Button size="xs" variant="subtle" color="red" onClick={() => setRows((rs) => rs.filter((_, j) => j !== i))}>Remove</Button>}
          </Group>
        ))}
        <Group gap="xs">
          <Button size="xs" variant="subtle" disabled={rows.length >= 8} onClick={() => setRows((rs) => [...rs, blank(runKey)])}>Add series</Button>
          <Button size="xs" variant="light" data-testid="rf-preview" disabled={!spec() || !anchor} onClick={() => void preview()}>Preview</Button>
          <Button size="xs" data-testid="rf-save" disabled={!spec() || !runKey} onClick={() => void save()}>Save figure with this run</Button>
        </Group>
        {!runKey && <Text size="xs" c="dimmed">Open a saved run to save a figure with it; previewing works without.</Text>}
        {err && <Alert color="red" variant="light" data-testid="rf-error">{err}</Alert>}
        {fig && <Stack gap={2} data-testid="rf-preview-chart"><MultiSeriesChart data={toChart(fig)} />
          {fig.series.map((s, i) => <Text key={i} size="xs" c="dimmed">{s.label}: {s.n} points · {s.source_mode} · t = 0 at {s.time_zero} · offset {s.offset_s} s</Text>)}</Stack>}
        {saved.map((f) => (
          <Group key={f.id} gap="xs" data-testid="rf-saved">
            <Text size="xs"><b>{f.spec.title ?? `Figure ${f.id}`}</b> · {f.spec.series.length} series · {f.n_points} points · {f.sources.map((s) => `${s.run_id} (${s.source_mode})`).join(', ')}</Text>
            <Button size="compact-xs" variant="light" onClick={() => void reopen(f.id)}>Reopen</Button>
            {runKey && <Button size="compact-xs" variant="subtle" component="a" href={portalApi.figureDataUrl(runKey, f.id)} download>Data CSV</Button>}
          </Group>
        ))}
        {reopened && (
          <Stack gap={2} data-testid="rf-reopened">
            {reopened.error ? <Alert color="yellow" variant="light">The saved spec is kept but cannot be re-rendered now: {reopened.error}</Alert>
              : <Text size="xs" data-testid="rf-match">{reopened.matches ? 'Re-rendered from the saved run records: data matches what was saved.' : 'Re-rendered, but the data differs from what was saved.'}</Text>}
            {reopened.fig && <MultiSeriesChart data={toChart(reopened.fig)} />}
          </Stack>
        )}
      </Stack>
    </Card>
  );
}
