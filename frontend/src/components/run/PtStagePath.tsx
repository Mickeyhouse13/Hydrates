/** A cooling-and-hold run's measured path with its stages: on P-T Trajectory for a run on this computer, and in a reopened package.
 * Draws only what the record holds. "Entered the region" is the model's statement and "hydrate detected" the reviewer's; they are never merged. */
import { useMemo, useState } from 'react';
import { Alert, Anchor, Badge, Button, Card, Grid, Group, NumberInput, Select, Stack, Table, Text, Title } from '@mantine/core';
import { SimpleChart, type ChartMark, type ChartSeries } from '../SimpleChart';
import type { PtStage, PtStageEvidence, PtStageRecord } from '../../types/ptStages';

const PLAN = '#1c7ed6', MEASURED = '#e03131', INK = '#212529', ONSET = '#2b8a3e';
const f = (v: number | null | undefined, d = 2) => (v == null || !Number.isFinite(v) ? '—' : v.toFixed(d).replace(/^-(0\.?0*)$/, '$1'));
const STATUS_COLOR: Record<string, string> = { confirmed: 'green', skipped: 'orange', open: 'blue', marked: 'blue', 'not confirmed': 'red' };

/** Minutes from time zero (the start of cooling) once it exists, otherwise from the start of the record. */
const clock = (r: PtStageRecord) => (t: number) => (t - (r.time_zero_s ?? 0)) / 60;

/** x/y with a break (NaN) inside every recorded gap, so missing data is never drawn as a straight line. */
function broken(t: number[], x: (number | null)[], y: (number | null)[], gaps: [number, number][]) {
  const out = { x: [] as number[], y: [] as number[] };
  let last: number | null = null;
  t.forEach((ti, i) => {
    const a = x[i], b = y[i];
    if (a === null || b === null) return;
    if (last !== null && gaps.some(([g0, g1]) => g0 < ti && g1 > last!)) { out.x.push(NaN); out.y.push(NaN); }
    out.x.push(a); out.y.push(b); last = ti;
  });
  return out;
}

/** The measured (T, P) nearest to a time, if there is one within 30 s or two sample intervals. */
function at(r: PtStageRecord, t: number | null) {
  if (t === null) return null;
  const { t_s, t_c, p_bar } = r.trace;
  let k = -1;
  t_s.forEach((x, i) => { if (t_c[i] !== null && p_bar[i] !== null && (k < 0 || Math.abs(x - t) < Math.abs(t_s[k] - t))) k = i; });
  const step = t_s.length > 1 ? (t_s[t_s.length - 1] - t_s[0]) / (t_s.length - 1) : 0;
  return k >= 0 && Math.abs(t_s[k] - t) <= Math.max(30, 2 * step) ? { t: t_c[k]!, p: p_bar[k]! } : null;
}

function hydrateText(r: PtStageRecord): { label: string; text: string; color: string } {
  const h = r.hydrate, m = clock(r), when = (t: number | null | undefined) => (t == null ? 'an unknown time' : `${f(m(t), 1)} min`);
  switch (h.state) {
    case 'detected': return { label: 'Hydrate detected', color: 'green',
      text: `Reviewed${h.actor ? ` by ${h.actor}` : ''}: first positive observation at ${when(h.first_positive_s)}. ${h.last_negative_s === null
        ? 'No usable negative observation was recorded before it, so the start of formation is not bracketed.' : `Last usable negative at ${when(h.last_negative_s)}; formation started between the two.`}` };
    case 'not detected': return { label: 'Hydrate not detected', color: 'blue', text: `Reviewed: no hydrate seen up to the last usable observation, at ${when(h.last_negative_s)}.` };
    case 'inconclusive': return { label: 'Review inconclusive', color: 'yellow', text: 'The reviewer could not decide from the recorded evidence.' };
    case 'invalid': return { label: 'Run judged invalid', color: 'red', text: 'The reviewer marked this run as invalid.' };
    default: return { label: 'Not reviewed', color: 'gray', text: h.candidate_s != null
      ? `An automatic candidate at ${when(h.candidate_s)} waits for review. It is not a detection until confirmed in Run Review.` : 'Hydrate detection is decided in Run Review, from the spectra and frames.' };
  }
}

function regionText(r: PtStageRecord): string {
  const g = r.region;
  if (g.state !== 'entered') return g.reason ?? '';
  return g.already_inside_at_start ? 'The recorded path is inside the region from its first sample.'
    : `At ${f(clock(r)(g.t_s!), 1)} min: ${f(g.t_c)} °C, ${f(g.p_bar, 1)} bar abs. A model statement, not hydrate detection.`;
}

export function PtStagePath({ rec: r, evidenceHref, onMark }: {
  rec: PtStageRecord;
  evidenceHref?: (e: PtStageEvidence) => string | null;
  /** imported data only: mark where a stage starts. Resolves to an error text, or null. */
  onMark?: (index: number, t_s: number) => Promise<string | null>;
}) {
  const st = r.settings, m = clock(r);
  const xLabel = r.time_zero_s !== null ? 'Time from the start of cooling (min)' : r.time_basis.replace('seconds', 'Minutes');
  const started = r.stages.filter((s) => s.start_s !== null);
  const marks: ChartMark[] = started.map((s) => ({ x: m(s.start_s!), label: String(s.number) }));
  const h = hydrateText(r);
  const pathOk = r.pressure.missing === null && r.temperature.missing === null && !st.bench;

  const { diagram, temp, press } = useMemo(() => {
    const { t_s, t_c, p_bar, planned_c } = r.trace, min = t_s.map(clock(r));
    const gT = r.stages.flatMap((s) => s.gaps.temperature), gP = r.stages.flatMap((s) => s.gaps.pressure);
    const pt = broken(t_s, t_c, p_bar, [...gT, ...gP]), eq = r.equilibrium;
    const pts = (label: string, rows: { at: ReturnType<typeof at>; name: string }[], color: string): ChartSeries[] => {
      const ok: typeof rows = [];
      for (const x of rows) {                                                    // stages that start at the same place share one marker
        const same = x.at && ok.find((o) => Math.abs(o.at!.t - x.at!.t) < 0.4 && Math.abs(o.at!.p - x.at!.p) < 0.5);
        if (same) same.name += `, ${x.name}`; else if (x.at) ok.push({ ...x });
      }
      return ok.length ? [{ label, color, style: 'points', x: ok.map((x) => x.at!.t), y: ok.map((x) => x.at!.p), labels: ok.map((x) => x.name) }] : [];
    };
    const d: ChartSeries[] = [
      ...(eq ? [{ label: 'Hydrate thermodynamically favored', x: eq.t_c, y: eq.p_bar, color: PLAN, style: 'area' as const },
        { label: `${eq.gas} equilibrium (model)`, x: eq.t_c, y: eq.p_bar, color: INK }] : []),
      ...(r.settings.pressure_bar !== null ? [{ label: 'Planned path', x: [r.settings.start_c, r.settings.hold_c], y: [r.settings.pressure_bar, r.settings.pressure_bar], color: PLAN, style: 'dashed' as const }] : []),
      { label: 'Measured path', ...pt, color: MEASURED },
      ...pts('Stage start', r.stages.map((s) => ({ name: String(s.number), at: at(r, s.start_s) })), INK),
      ...pts('Reviewed observation', [{ name: 'last −', at: at(r, r.hydrate.last_negative_s) }, { name: 'first +', at: at(r, r.hydrate.first_positive_s) }], ONSET),
    ];
    const line = (label: string, y: (number | null)[], color: string, gaps: [number, number][], style?: 'dashed'): ChartSeries => ({ label, color, style, ...broken(t_s, min, y, gaps) });
    return { diagram: d, temp: [line('Planned', planned_c, PLAN, [], 'dashed'), line('Measured', t_c, MEASURED, gT)], press: [line('Measured', p_bar, MEASURED, gP)] };
  }, [r]);
  const tRange = diagram.flatMap((s) => s.x).filter(Number.isFinite);
  const onset: ChartMark[] = [
    ...(r.hydrate.last_negative_s !== null ? [{ x: m(r.hydrate.last_negative_s), label: 'last −', color: ONSET }] : []),
    ...(r.hydrate.first_positive_s !== null ? [{ x: m(r.hydrate.first_positive_s), label: 'first +', color: ONSET }] : []),
  ];
  const base = r.stages.find((s) => s.role === 'baseline');
  const past = started.some((s) => s.role === 'stabilize' || s.role === 'cool');
  const lacking = base && past ? (['spectrum', 'frame'] as const).filter((k) => !base.evidence.some((e) => e.kind === k)) : [];

  return (
    <Card withBorder data-testid="pt-stages" data-live={String(r.live)}>
      <Group justify="space-between" mb="xs">
        <Title order={4}>Cooling-and-hold path</Title>
        <Group gap={6}>
          {r.simulated && <Badge color="yellow">Simulation</Badge>}
          {st.bench && <Badge color="gray">Unpressurized bench test</Badge>}
          {r.live && <Badge color="green" variant="light">Run open</Badge>}
        </Group>
      </Group>
      <Grid mb="xs">
        <Grid.Col span={{ base: 12, sm: 6 }} data-testid="pt-region" data-state={r.region.state}>
          <Text size="sm" fw={600}>{r.region.state === 'entered' ? 'Entered the region where hydrate is thermodynamically favored' : r.region.state === 'not entered' ? 'Outside the modeled hydrate region' : 'Modeled hydrate region: unavailable'}</Text>
          <Text size="xs" c="dimmed">{regionText(r)}</Text>
        </Grid.Col>
        <Grid.Col span={{ base: 12, sm: 6 }} data-testid="pt-hydrate" data-state={r.hydrate.state}>
          <Badge color={h.color} variant="light">{h.label}</Badge>
          <Text size="xs" c="dimmed">{h.text}</Text>
        </Grid.Col>
      </Grid>
      {lacking.length > 0 && <Alert color="yellow" variant="light" mb="xs" p="xs" data-testid="pt-no-baseline">No baseline {lacking.join(' or ')} was recorded during stage 1, before the conditions changed.</Alert>}
      {!pathOk && (
        <Alert color="yellow" variant="light" mb="xs" p="xs" title="Measured P–T path unavailable" data-testid="pt-path-unavailable">
          {st.bench ? 'This is a temperature-only rehearsal, so no pressure is compared with the plan.' : r.temperature.missing ?? r.pressure.missing} The temperature trace and the stages are shown below.
        </Alert>
      )}
      <Grid>
        {pathOk && <Grid.Col span={{ base: 12, lg: 6 }}><SimpleChart title="Pressure–temperature path" series={diagram} xLabel={`${r.temperature.label} (°C)`} yLabel="Pressure (bar abs)" height={440} xMin={Math.min(...tRange) - 1} xMax={Math.max(...tRange) + 1.5} /></Grid.Col>}
        {r.temperature.missing === null && <Grid.Col span={{ base: 12, lg: pathOk ? 6 : 12 }}>
          <SimpleChart title="Temperature over time" series={temp} marks={[...marks, ...onset]} xLabel={xLabel} yLabel={`${r.temperature.label} (°C)`} height={260} />
          {pathOk && <SimpleChart title="Pressure over time" series={press} marks={marks} xLabel={xLabel} yLabel="Pressure (bar abs)" height={180} />}
        </Grid.Col>}
      </Grid>
      <Text size="xs" c="dimmed">
        Temperature is measured at the {r.temperature.location}. Numbers mark where each stage starts; breaks in a line are missing readings.
        {r.equilibrium && ` Equilibrium: ${r.equilibrium.model.reference}.`}
      </Text>
      <StageTable r={r} evidenceHref={evidenceHref} />
      {r.can_mark && onMark && <MarkStage r={r} onMark={onMark} />}
    </Card>
  );
}

function StageTable({ r, evidenceHref }: { r: PtStageRecord; evidenceHref?: (e: PtStageEvidence) => string | null }) {
  const m = clock(r);
  const gapText = (s: PtStage) => (['temperature', 'pressure'] as const).filter((k) => s.gaps[k].length)
    .map((k) => `${k}: ${s.gaps[k].length} (longest ${f(Math.max(...s.gaps[k].map(([a, b]) => b - a)), 0)} s)`).join('; ') || 'none';
  return (
    <Table.ScrollContainer minWidth={760} mt="sm">
      <Table fz="xs" verticalSpacing={4} data-testid="pt-stage-table">
        <Table.Thead><Table.Tr>
          {['Stage', 'Status', 'Start (min)', 'T at start (°C)', 'P at start (bar abs)', 'Criteria met (min)', 'Largest deviation (K)', 'Missing data', 'Evidence'].map((x) => <Table.Th key={x}>{x}</Table.Th>)}
        </Table.Tr></Table.Thead>
        <Table.Tbody>
          {r.stages.map((s) => {
            const open = s.start_s !== null;
            return (
              <Table.Tr key={s.id} data-testid={`pt-stage-${s.number}`}>
                <Table.Td>{s.number}. {s.title}{s.note && <Text size="xs" c="dimmed">{s.note}</Text>}</Table.Td>
                <Table.Td><Badge size="xs" variant="light" w="max-content" color={STATUS_COLOR[s.status] ?? 'gray'}>{s.status}</Badge></Table.Td>
                <Table.Td>{open ? f(m(s.start_s!), 1) : '—'}</Table.Td><Table.Td>{f(s.t_c)}</Table.Td><Table.Td>{f(s.p_bar)}</Table.Td>
                <Table.Td>{s.criteria_met_s === null ? '—' : f(m(s.criteria_met_s), 1)}</Table.Td><Table.Td>{f(s.max_from_plan_k)}</Table.Td>
                <Table.Td>{open ? gapText(s) : '—'}</Table.Td>
                <Table.Td>{s.evidence.length === 0 ? (open ? 'none' : '—') : (
                  <details>
                    <summary>{(['spectrum', 'frame'] as const).map((k) => [k, s.evidence.filter((e) => e.kind === k).length] as const).filter(([, n]) => n)
                      .map(([k, n]) => `${n} ${k === 'spectrum' ? (n > 1 ? 'spectra' : 'spectrum') : n > 1 ? 'frames' : 'frame'}`).join(', ')}</summary>
                    {s.evidence.map((e) => {
                      const href = evidenceHref?.(e), text = `${e.kind} at ${f(m(e.t_s), 1)} min${e.arrival_time_only ? ' (arrival time)' : ''}`;
                      return <div key={e.id}>{href ? <Anchor size="xs" href={href} target="_blank">{text}</Anchor> : text}</div>;
                    })}
                  </details>)}
                </Table.Td>
              </Table.Tr>
            );
          })}
        </Table.Tbody>
      </Table>
    </Table.ScrollContainer>
  );
}

function MarkStage({ r, onMark }: { r: PtStageRecord; onMark: (index: number, t_s: number) => Promise<string | null> }) {
  const [stage, setStage] = useState('1');
  const [min, setMin] = useState<number | string>('');
  const [err, setErr] = useState<string | null>(null);
  const last = r.trace.t_s.at(-1) ?? 0;
  return (
    <Stack gap={4} mt="sm" data-testid="pt-mark">
      <Text size="sm" fw={600}>Mark where a stage starts on the imported record</Text>
      <Group align="flex-end" gap="xs">
        <Select size="xs" label="Stage" data={r.stages.map((s) => ({ value: String(s.index), label: `${s.number}. ${s.title}` }))} value={stage} onChange={(v) => v && setStage(v)} allowDeselect={false} />
        <NumberInput size="xs" label={`Minutes since the first sample (0–${f(last / 60, 1)})`} value={min} onChange={setMin} min={0} decimalScale={3} w={260} />
        <Button size="xs" disabled={min === ''} onClick={async () => { setErr(await onMark(Number(stage), Number(min) * 60)); }}>Mark start</Button>
      </Group>
      {err && <Text size="xs" c="red" data-testid="pt-mark-error">{err}</Text>}
    </Stack>
  );
}
