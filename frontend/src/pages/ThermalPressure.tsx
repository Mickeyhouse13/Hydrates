/** Thermal & Pressure monitoring: aligned temperature and pressure charts for the selected run on one time axis, with a
 * shared cursor, follow-latest / fixed-window modes, explicit data gaps and operator notes on a point or interval.
 * Read-only for instruments: the only write is an application note. */
import { useMemo, useState } from 'react';
import { Alert, Badge, Button, Card, Grid, Group, Select, SegmentedControl, Slider, Stack, Table, Text, TextInput, Title } from '@mantine/core';
import { IconAlertTriangle } from '@tabler/icons-react';
import type { TelemetryFrame } from '../types';
import type { SourceData } from '../hooks/useSourceData';
import type { LabRun } from '../types/runControl';
import type { Annotation } from '../types/portal';
import { useMonitorData, useMonitorParams } from '../hooks/useMonitorData';
import { MonitorBar } from '../components/monitor/MonitorBar';
import { MonitorChart, type Band } from '../components/monitor/MonitorChart';
import { SelectionNote } from '../components/monitor/SelectionNote';
import { SampleDisplay } from '../components/SampleDisplay';
import { TeLogPanel } from '../components/TeLogPanel';
import { detectGaps, formatX, nearestIndex, type Basis } from '../utils/monitor';

interface Props { frames: TelemetryFrame[]; source: SourceData; run?: LabRun | null }

const TRAIL = [{ value: '60', label: 'Last 1 min' }, { value: '300', label: 'Last 5 min' }, { value: '900', label: 'Last 15 min' }, { value: '0', label: 'Whole run' }];

const isoOrNum = (v: string, basis: Basis): number | null => {
  if (basis === 'timestamp') { const ms = Date.parse(v); return Number.isFinite(ms) ? ms / 1000 : null; }
  const n = Number(v); return Number.isFinite(n) ? n : null;
};
const showX = (x: number | null, basis: Basis) => (x === null ? '' : basis === 'timestamp' ? new Date(x * 1000).toISOString() : String(+x.toFixed(2)));

function WindowInputs({ basis, from, to, onApply }: { basis: Basis; from: number | null; to: number | null; onApply: (a: number, b: number) => void }) {
  const [a, setA] = useState(showX(from, basis));
  const [b, setB] = useState(showX(to, basis));
  const pa = isoOrNum(a, basis), pb = isoOrNum(b, basis);
  const ok = pa !== null && pb !== null && pb > pa;
  return (
    <Group gap="xs" align="flex-end">
      <TextInput size="xs" label={basis === 'timestamp' ? 'From (UTC)' : 'From (s)'} value={a} onChange={(e) => setA(e.currentTarget.value)} data-testid="window-from" w={190} />
      <TextInput size="xs" label={basis === 'timestamp' ? 'To (UTC)' : 'To (s)'} value={b} onChange={(e) => setB(e.currentTarget.value)} data-testid="window-to" w={190} />
      <Button size="xs" variant="light" disabled={!ok} onClick={() => ok && onApply(pa!, pb!)} data-testid="window-apply">Apply window</Button>
    </Group>
  );
}

export function ThermalPressure({ frames, source, run: ctxRun = null }: Props) {
  const [params, update] = useMonitorParams();
  const data = useMonitorData(source, ctxRun, params);
  const { points, basis } = data;
  const [trail, setTrail] = useState('300');
  const [localSel, setLocalSel] = useState<{ from: number; to: number } | null>(null);
  const [pend, setPend] = useState<number | null>(null);
  const [anchor, setAnchor] = useState<number | null>(null);

  const gaps = useMemo(() => detectGaps(points), [points]);
  const noteSel = params.note !== null && params.from !== null && params.to !== null ? { from: params.from, to: params.to } : null;
  const selection = localSel ?? noteSel;
  const last = points.at(-1)?.x ?? null, first = points[0]?.x ?? null;

  let xRange: [number, number] | null = null;
  if (!params.follow && params.from !== null && params.to !== null) {
    const pad = noteSel ? Math.max((params.to - params.from) * 2, 60) : 0;
    xRange = [params.from - pad, params.to + pad];
  } else if (last !== null && first !== null && Number(trail) > 0) xRange = [Math.max(first, last - Number(trail)), last];

  const cursorX = params.at ?? (noteSel ? noteSel.from : null);
  const ci = cursorX !== null ? nearestIndex(points, cursorX) : -1;
  const cp = ci >= 0 ? points[ci] : null;
  const bands: Band[] = data.annotations.filter((a) => a.monitor && a.monitor.time_basis === (basis === 'timestamp' ? 'source_timestamp' : 'elapsed'))
    .map((a) => ({ from: a.monitor!.x_from, to: a.monitor!.x_to, id: a.id }));

  const pick = (x: number) => { setLocalSel({ from: x, to: x }); update({ at: x, basis }); };
  const span = (a: number, b: number) => setLocalSel({ from: a, to: b });
  const step = (d: number) => { const i = Math.min(points.length - 1, Math.max(0, (ci < 0 ? points.length - 1 : ci) + d)); if (points[i]) { update({ at: points[i].x, basis }); setLocalSel({ from: points[i].x, to: points[i].x }); } };
  const openNote = (a: Annotation) => { const m = a.monitor!; setLocalSel(null); update({ run: data.run?.run_id ?? params.run, basis: m.time_basis === 'source_timestamp' ? 'timestamp' : 'elapsed', from: m.x_from, to: m.x_to, follow: false, note: a.id, at: null }, false); };

  const channelsMissing = [!points.some((p) => p.tC !== null) && 'rail temperature', !points.some((p) => p.pBar !== null) && 'upstream pressure'].filter(Boolean) as string[];
  const latestFrame = frames.length ? frames[frames.length - 1] : null;
  const extra = data.review || source.mode === 'CSV_IMPORT';
  const pbKnown = data.pressureBasis === 'absolute' || data.pressureBasis === 'gauge';
  const sk = data.key ?? data.run?.run_id ?? null;

  return (
    <Stack gap="md">
      <Title order={3}>Thermal &amp; Pressure</Title>
      <Alert icon={<IconAlertTriangle size={16} />} color="orange" variant="light">
        <Text size="sm" fw={600}>Safety: Monitoring only</Text>
        <Text size="xs">
          This page does not control temperature or pressure. The TEC controller and back-pressure regulator operate independently, with their own interlocks.
          The only thing it saves is an operator note in the application's records.
        </Text>
      </Alert>
      <TeLogPanel frames={frames} runKey={data.run?.run_id ?? null} />
      <MonitorBar data={data} params={params} onOnly={(v) => update({ only: v })} here="/thermal" />
      <Text size="xs" c="dimmed" data-testid="thermal-data-info" data-count={points.length} data-state={data.state} data-review={String(data.review)}
        data-basis={basis} data-first-x={first ?? ''} data-last-x={last ?? ''} data-gaps={gaps.length}
        data-revisions={[...new Set(points.map((p) => p.rev ?? 'none'))].sort().join(',')} data-run={data.run?.run_id ?? ''}>
        {data.run ? `Run ${data.run.run_id} · source revision ${data.run.source.bound_revision} · ` : ''}{points.length} samples
        {first !== null && last !== null ? ` · ${formatX(first, basis)} → ${formatX(last, basis)}` : ''}
        {' · '}units: rail temperature °C, upstream pressure bar ({pbKnown ? data.pressureBasis : 'basis unknown'}) · time axis: {basis === 'timestamp' ? 'source timestamps (original, UTC)' : 'seconds since run start'}
      </Text>
      {data.sourceMode && !pbKnown && data.state === 'ready' && (
        <Alert color="yellow" variant="light" data-testid="thermal-pressure-basis">The pressure basis (absolute or gauge) is unknown for this source, so pressure is shown without a reference and no equilibrium result is derived from it.</Alert>
      )}

      {data.state === 'ready' && (
        <>
          <Group gap="md" align="flex-end">
            <SegmentedControl size="xs" value={params.follow ? 'follow' : 'fixed'} aria-label="Window mode" data-testid="window-mode"
              onChange={(v) => update(v === 'follow' ? { follow: true, from: null, to: null, note: null } : { follow: false, from: xRange?.[0] ?? first, to: xRange?.[1] ?? last, note: null })}
              data={[{ label: 'Follow latest', value: 'follow' }, { label: 'Fixed window', value: 'fixed' }]} />
            {params.follow
              ? <Select size="xs" w={140} data={TRAIL} value={trail} onChange={(v) => setTrail(v ?? '300')} allowDeselect={false} aria-label="Trailing window" />
              : <WindowInputs key={`${params.from}-${params.to}`} basis={basis} from={params.from} to={params.to} onApply={(a, b) => update({ from: a, to: b, follow: false, note: null })} />}
          </Group>

          <Card withBorder p="sm" data-testid="thermal-charts">
            <Stack gap="xs">
              <MonitorChart testId="chart-temperature" points={points} channel="tC" label="Rail temperature" unit="°C" color="#e03131" basis={basis}
                xRange={xRange} cursorX={cursorX} selection={selection} gaps={gaps} bands={bands} syncKey="mon-thermal" onPick={pick} onSpan={span} />
              <MonitorChart testId="chart-pressure" points={points} channel="pBar" label="Upstream pressure" unit="bar" color="#1971c2" basis={basis}
                xRange={xRange} cursorX={cursorX} selection={selection} gaps={gaps} bands={bands} syncKey="mon-thermal" onPick={pick} onSpan={span} />
            </Stack>
            {channelsMissing.length > 0 && <Text size="xs" c="dimmed">Missing channels: {channelsMissing.join(', ')}.</Text>}
          </Card>

          <Grid>
            <Grid.Col span={{ base: 12, md: 7 }}>
              <Card withBorder p="sm" data-testid="cursor-card">
                <Stack gap="xs">
                  <Group justify="space-between">
                    <Text fw={600} size="sm">Time cursor</Text>
                    <Group gap="xs">
                      <Button size="compact-xs" variant="light" onClick={() => step(-1)} aria-label="Previous sample" data-testid="cursor-prev">‹ Prev</Button>
                      <Button size="compact-xs" variant="light" onClick={() => step(1)} aria-label="Next sample" data-testid="cursor-next">Next ›</Button>
                      <Button size="compact-xs" variant="light" disabled={!cp} onClick={() => { if (cp) { setAnchor(cp.x); setLocalSel({ from: cp.x, to: cp.x }); } }} data-testid="mark-start">Mark start</Button>
                      <Button size="compact-xs" variant="light" disabled={!cp || anchor === null} onClick={() => { if (cp && anchor !== null) setLocalSel({ from: Math.min(anchor, cp.x), to: Math.max(anchor, cp.x) }); }} data-testid="mark-end">Mark end</Button>
                      <Button size="compact-xs" variant="subtle" onClick={() => { setPend(null); setLocalSel(null); setAnchor(null); update({ at: null, follow: true, from: null, to: null, note: null }); }} data-testid="cursor-latest">Latest</Button>
                    </Group>
                  </Group>
                  {points.length > 1 && (
                    <Slider size="sm" min={0} max={points.length - 1} step={1} value={pend !== null && points[pend]?.x !== cursorX ? pend : Math.max(ci, 0)} label={null} thumbLabel="Scrub through samples" data-testid="cursor-slider"
                      onChange={(i) => { setPend(i); update({ at: points[i].x, basis }); setLocalSel({ from: points[i].x, to: points[i].x }); }} />
                  )}
                  {cp ? (
                    <Table fz="xs" data-testid="cursor-readout" data-x={cp.x}>
                      <Table.Tbody>
                        <Table.Tr><Table.Td>Observed ({basis === 'timestamp' ? 'source timestamp' : 'since run start'})</Table.Td><Table.Td data-testid="cursor-observed">{formatX(cp.x, basis)}</Table.Td></Table.Tr>
                        <Table.Tr><Table.Td>Received by the app</Table.Td><Table.Td>{cp.recvMs !== null ? new Date(cp.recvMs).toISOString() : 'not applicable (imported file)'}</Table.Td></Table.Tr>
                        <Table.Tr><Table.Td>Plan time</Table.Td><Table.Td>not part of recorded data — see the plan clock on P-T Trajectory</Table.Td></Table.Tr>
                        <Table.Tr><Table.Td>Rail temperature</Table.Td><Table.Td data-testid="cursor-t">{cp.tC !== null ? `${cp.tC.toFixed(2)} °C` : 'no data'}</Table.Td></Table.Tr>
                        <Table.Tr><Table.Td>Upstream pressure</Table.Td><Table.Td data-testid="cursor-p">{cp.pBar !== null ? `${cp.pBar.toFixed(2)} bar (${pbKnown ? data.pressureBasis : 'basis unknown'})` : 'no data'}</Table.Td></Table.Tr>
                        <Table.Tr><Table.Td>Source revision</Table.Td><Table.Td>{cp.rev ?? '—'}</Table.Td></Table.Tr>
                      </Table.Tbody>
                    </Table>
                  ) : <Text size="xs" c="dimmed" data-testid="cursor-empty">No cursor yet: click a chart, move the slider, or use Prev / Next to inspect a sample.</Text>}
                </Stack>
              </Card>
            </Grid.Col>
            <Grid.Col span={{ base: 12, md: 5 }}>
              <Card withBorder p="sm">
                <SelectionNote runKey={sk} run={data.run} chart="thermal" basis={basis} selection={selection} annotations={data.annotations}
                  onSaved={data.reloadAnnotations} onOpen={openNote} />
              </Card>
            </Grid.Col>
          </Grid>

          <Card withBorder p="sm" data-testid="gap-list">
            <Group gap="xs" mb={4}><Text fw={600} size="sm">Data gaps</Text><Badge size="sm" variant="light" color={gaps.length ? 'yellow' : 'gray'}>{gaps.length}</Badge></Group>
            {gaps.length === 0 ? <Text size="xs" c="dimmed">No gaps: samples are evenly spaced.</Text> : gaps.map((g) => (
              <Text size="xs" key={g.fromX} data-testid="gap-item">No samples for {g.seconds.toFixed(0)} s: {formatX(g.fromX, basis)} → {formatX(g.toX, basis)}</Text>))}
          </Card>

          <Card withBorder p="sm" data-testid="extra-channels">
            <Text fw={600} size="sm" mb={4}>Other channels</Text>
            {extra ? (
              <Text size="xs" c="dimmed" data-testid="extra-channels-empty">Ambient temperature and differential pressure are not part of {data.review ? 'this saved run' : 'imported data'}: the source only carries rail temperature and upstream pressure.</Text>
            ) : (
              <Group gap="xl">
                <SampleDisplay sample={latestFrame?.values.t_hot_c ?? null} label="T ambient" />
                <SampleDisplay sample={latestFrame?.values.dp_mbar ?? null} label="dP (estimate)" />
              </Group>
            )}
            <Text size="xs" c="dimmed" mt={4}>dp_mbar is an estimate from two absolute transducers; its uncertainty is too large to resolve early plugging.</Text>
          </Card>
        </>
      )}
    </Stack>
  );
}
