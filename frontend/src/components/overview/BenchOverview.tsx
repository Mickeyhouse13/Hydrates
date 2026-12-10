/** Overview for the Lab Controller bench: one run strip, four key readings, the recent trend beside what needs attention,
 * then the run's persisted events and its Raman / microscope evidence. Live readings in the live view; the selected
 * finished run's own record when reviewing it. Controls stay on their own pages: every summary links to its detail page. */
import { useEffect, useRef, useState } from 'react';
import { Anchor, Badge, Button, Card, Grid, Group, SegmentedControl, SimpleGrid, Stack, Text, Title } from '@mantine/core';
import { Link } from 'react-router-dom';
import { COLD_BLOCK_SHORT } from '../../constants/channels';
import { useRunEvidence } from '../../hooks/useRunEvidence';
import type { SourceData } from '../../hooks/useSourceData';
import type { LabRun } from '../../types/runControl';
import type { Transport } from '../../types/setup';
import { get } from '../../utils/api';
import { fmtTs } from '../portal/format';
import { WINDOWS, labLink, series, useLabData, useLabWindow, windowFor } from '../lab/data';
import { LabChart } from '../lab/LabChart';
import { attention, cards, eventLine, hms, sourceNames, type Card as CardModel, type Quality } from './overviewModel';

const QUALITY: Record<Quality, { color: string; text: string }> = {
  fresh: { color: 'green', text: 'Fresh' }, recorded: { color: 'blue', text: 'Recorded' },
  stale: { color: 'orange', text: 'Stale' }, unavailable: { color: 'gray', text: 'Unavailable' },
};
const LEVEL_COLOR = { error: 'red', warning: 'orange', info: 'blue' } as const;
const TRANSPORT_COLOR: Record<string, string> = { connected: 'green', connecting: 'yellow', disconnected: 'red' };
const FRESH_COLOR: Record<string, string> = { receiving: 'green', waiting: 'yellow', stalled: 'red', loaded: 'blue', loading: 'gray', error: 'red', 'no-source': 'gray' };

type Watcher = { state: string; scan_error: string | null; saving_to: { run_id: string } | null } | null;
const WATCHER: Record<string, { color: string; text: string }> = {
  watching: { color: 'green', text: 'Watcher: watching' }, off: { color: 'gray', text: 'Watcher off' },
  folder_missing: { color: 'red', text: 'Watch folder not found' }, not_configured: { color: 'gray', text: 'Watcher not set up' },
};

function recordingBadge(run: LabRun | null, saved: boolean) {
  if (!run) return { color: 'gray', text: 'Not recording' };
  if (run.recording.fault) return { color: 'red', text: 'Recording failed' };
  if (run.recording.active) return { color: 'red', text: 'Recording' };
  if (saved || run.status === 'ended') return { color: 'blue', text: run.status === 'interrupted' ? 'Interrupted' : 'Finished' };
  return { color: 'gray', text: { not_started: 'Not started', paused: 'Paused', interrupted: 'Interrupted' }[run.status as string] ?? 'Not recording' };
}

function RunStrip({ run, saved, finishedId, showView, source, transport }: {
  run: LabRun | null; saved: boolean; finishedId: string | null; showView: (v: string) => void; source: SourceData; transport: Transport;
}) {
  // The server's elapsed time at its last poll, counted on locally between polls while the run is running.
  const serverElapsed = useRef<number | null>(run?.elapsed_s ?? null);
  useEffect(() => { serverElapsed.current = run?.elapsed_s ?? null; }, [run?.elapsed_s]);
  const [clock, setClock] = useState<{ now: number; base: number | null; at: number }>({ now: 0, base: null, at: 0 });
  useEffect(() => {
    const tick = () => setClock((c) => {
      const now = Date.now(), b = serverElapsed.current;
      return b !== c.base ? { now, base: b, at: now } : { ...c, now };
    });
    tick();
    const id = setInterval(tick, 1000);
    return () => clearInterval(id);
  }, []);
  const nowMs = clock.now;
  const elapsed = run?.status === 'running' && clock.base !== null ? clock.base + Math.max(0, (clock.now - clock.at) / 1000) : run?.elapsed_s ?? null;
  const rec = recordingBadge(run, saved);
  const proto = run?.protocol;
  const step = proto ? proto.steps[proto.current_index] : null;
  const ageS = source.lastArrivalMs !== null && nowMs ? Math.max(0, Math.round((nowMs - source.lastArrivalMs) / 1000)) : null;
  const cell = (label: string, body: React.ReactNode) => <div><Text size="xs" c="dimmed">{label}</Text>{body}</div>;
  return (
    <Card withBorder p="sm" data-testid="run-status-panel" data-view={saved ? 'saved' : 'live'}>
      <Group justify="space-between" align="center" wrap="wrap" gap="md">
        <Group gap="xl" wrap="wrap">
          {cell(saved ? 'Saved run' : run ? 'Active run' : 'Run', <Text fw={700} data-testid="status-run-id">{run ? run.run_id : 'none selected'}</Text>)}
          {cell('Recording', <Badge color={rec.color} variant={rec.text === 'Recording' ? 'filled' : 'light'} data-testid="ov-recording">{rec.text}</Badge>)}
          {cell('Elapsed', <Text fw={600} ff="monospace" data-testid="ov-elapsed">{run ? hms(elapsed) : '—'}</Text>)}
          {cell('Protocol step', <Text fw={600} data-testid="status-step">{step ? `${proto!.current_index + 1}/${proto!.steps.length} ${step.title}` : proto ? 'complete' : '—'}</Text>)}
          {cell('Source', <Text fw={600} data-testid="ov-source">{run ? run.source.label : 'Lab Controller'}</Text>)}
          {cell('View', <Badge variant="outline" color={saved ? 'blue' : 'green'} data-testid="ov-view">{saved ? `Saved run ${run?.run_id ?? ''}` : 'Live'}</Badge>)}
        </Group>
        <Group gap="xs">
          {finishedId && <SegmentedControl size="xs" aria-label="Live or saved run" data-testid="lab-view" value={saved ? 'saved' : 'live'} onChange={showView}
            data={[{ value: 'live', label: 'Live' }, { value: 'saved', label: 'Saved run' }]} />}
          {run ? <Button component={Link} to={`/experiments/${encodeURIComponent(run.run_id)}`} variant="light" data-testid="ov-open-run">Open run →</Button>
            : <Button component={Link} to="/protocols" variant="light" data-testid="ov-open-run">Go to Run Control →</Button>}
        </Group>
      </Group>
      <Group gap="xs" mt={6}>
        {!saved && <Badge size="xs" variant="outline" color={TRANSPORT_COLOR[transport]} data-testid="status-transport">Stream: {transport}</Badge>}
        {!saved && <Badge size="xs" variant="outline" color={FRESH_COLOR[source.status]} data-testid="status-freshness">Samples: {source.status}{ageS !== null ? ` (${ageS} s ago)` : ''}</Badge>}
        {saved && <Badge size="xs" variant="outline" color="blue" data-testid="status-availability">Saved record: readings and trends from run {run?.run_id}</Badge>}
        {!run && <Text size="xs" c="dimmed" data-testid="ov-no-run">No run selected · live readings are not being recorded</Text>}
        {run && run.status === 'running' && !run.recording.active && !saved && <Text size="xs" c="orange" data-testid="ov-not-recording">This run is not recording samples.</Text>}
      </Group>
    </Card>
  );
}

type LinkTo = (path: string, at?: number | null) => string;

function ReadingCard({ c, linkTo }: { c: CardModel; linkTo: LinkTo }) {
  const q = QUALITY[c.quality];
  return (
    <Card withBorder radius="md" p="md" data-testid={c.id} data-quality={c.quality}>
      <Group justify="space-between" wrap="nowrap" align="flex-start">
        <Text size="sm" fw={600} c="dimmed">{c.title}</Text>
        <Badge size="sm" variant="light" color={q.color} data-testid={`${c.id}-quality`}>{q.text}</Badge>
      </Group>
      <Text fz={30} fw={700} lh={1.3} c={c.dimmed ? 'dimmed' : undefined} data-testid={`${c.id}-value`}>
        {c.value} {c.value !== '—' && <Text span size="sm" c="dimmed">{c.unit}</Text>}
      </Text>
      <Text size="xs" c="dimmed">{c.source}</Text>
      {c.details.map((d) => <Text key={d} size="xs" c="dimmed">{d}</Text>)}
      <Group justify="space-between" mt={6} wrap="nowrap">
        <Anchor component={Link} to={linkTo(c.link.to)} size="xs" fw={600} data-testid={`${c.id}-link`}>{c.link.label} →</Anchor>
        <Text size="xs" c={c.quality === 'stale' ? 'orange' : 'dimmed'} data-testid={`${c.id}-sample`}>{c.sample}</Text>
      </Group>
    </Card>
  );
}

function Evidence({ run }: { run: LabRun | null }) {
  const { items, loading } = useRunEvidence(run?.run_id ?? null);
  const [watcher, setWatcher] = useState<Watcher | 'unknown'>(null);
  useEffect(() => {
    let alive = true;
    const read = () => get<Watcher>('/api/labspec/status').then((s) => { if (alive) setWatcher(s); }).catch(() => { if (alive) setWatcher('unknown'); });
    read();
    const id = setInterval(read, 5000);
    return () => { alive = false; clearInterval(id); };
  }, []);
  const w = watcher && watcher !== 'unknown' ? (watcher.scan_error ? { color: 'red', text: 'Watcher scan error' } : WATCHER[watcher.state]) ?? null : null;
  const raman = items?.filter((e) => e.kind === 'raman') ?? [];
  const images = items?.filter((e) => e.kind === 'image') ?? [];
  const when = (e: { acquired_utc: string | null; captured_utc: string | null; imported_utc: string | null }) => e.acquired_utc ?? e.captured_utc ?? e.imported_utc ?? '';
  const latest = [...(items ?? [])].sort((a, b) => when(b).localeCompare(when(a)))[0] ?? null;
  const key = run ? encodeURIComponent(run.run_id) : '';
  return (
    <Card withBorder radius="md" p="md" h="100%" data-testid="ov-evidence">
      <Group justify="space-between" wrap="nowrap">
        <Title order={5}>Raman & microscope evidence</Title>
        <Badge variant="light" color={w?.color ?? 'gray'} data-testid="ov-watcher">{w?.text ?? 'Watcher status unknown'}</Badge>
      </Group>
      <Text size="xs" c="dimmed" mb="sm">HORIBA LabRAM HR Evolution · LabSpec 6</Text>
      <SimpleGrid cols={2} mb="xs">
        <div><Text size="xs" c="dimmed">Raman spectra</Text><Text fz={22} fw={700} data-testid="ov-raman-count">{run ? raman.length : '—'}</Text></div>
        <div><Text size="xs" c="dimmed">Microscope images</Text><Text fz={22} fw={700} data-testid="ov-image-count">{run ? images.length : '—'}</Text></div>
      </SimpleGrid>
      <Text size="sm" mb="xs" data-testid="ov-evidence-latest">
        {!run ? 'No run selected.' : loading ? 'Loading…' : latest
          ? <>Latest: <Anchor component={Link} to={`/raman-microscope?${new URLSearchParams({ section: latest.kind === 'image' ? 'microscope' : 'raman', run: run.run_id, item: latest.id })}`} data-testid="ov-evidence-latest-link">
            {latest.original_filename ?? latest.file.split('/').pop()}</Anchor>{when(latest) ? ` · ${fmtTs(when(latest))}` : ''}</>
          : 'No files attached to this run yet.'}
      </Text>
      <Group gap="md">
        <Anchor component={Link} to={run ? `/raman-microscope?run=${key}` : '/raman-microscope'} size="sm" fw={600}>Open Raman & Microscope →</Anchor>
        <Anchor component={Link} to={run ? `/raman-microscope?section=raman&run=${key}` : '/raman-microscope?section=raman'} size="sm" data-testid="ov-manual-import">Manual import →</Anchor>
      </Group>
    </Card>
  );
}

export function BenchOverview({ run, source, transport }: { run: LabRun | null; source: SourceData; transport: Transport }) {
  const [seconds, setSeconds] = useLabWindow();
  const { history, instruments, savedId, offline, finishedId, showView, at } = useLabData(seconds, run);
  const saved = !!savedId;
  const readings = cards(history, instruments, offline, saved);
  const items = attention(history, instruments, offline, run, saved);
  const names = sourceNames(instruments);
  const times = history?.points.map((p) => p.t) ?? [];
  const to = history?.now ?? 0;
  const from = saved ? times[0] ?? to : to - seconds;
  const events = run ? [...run.events].sort((a, b) => b.ts_utc.localeCompare(a.ts_utc)).slice(0, 6) : [];
  // Monitor pages open with the same run (saved view) or the same live window, and at the item's moment when it has one.
  const linkTo: LinkTo = (path, at = null) => {
    if (path !== '/thermal' && path !== '/hydrodynamics') return path;
    if (saved) return labLink(path, { run: savedId, at });
    if (at && history) {
      const age = history.now - at;                            // negative: a moment after the server's now (clock skew)
      const w = age >= 0 ? windowFor(age) : null;
      if (w) return labLink(path, { win: Math.max(w, seconds), at });
      if (run) return labLink(path, { run: run.run_id, at });
    }
    return labLink(path, { win: seconds, at });
  };
  const windowLabel = saved ? 'whole run' : `last ${WINDOWS.find((w) => Number(w.value) === seconds)?.label ?? `${Math.round(seconds / 60)} min`}`;

  return (
    <Stack gap="md" data-testid="bench-overview" data-offline={offline ? 'true' : 'false'}>
      <RunStrip run={run} saved={saved} finishedId={finishedId} showView={showView} source={source} transport={transport} />
      <SimpleGrid cols={{ base: 1, sm: 2, lg: readings.length > 4 ? 5 : 4 }}>
        {readings.map((c) => <ReadingCard key={c.id} c={c} linkTo={linkTo} />)}
      </SimpleGrid>
      <Grid>
        <Grid.Col span={{ base: 12, md: 8 }}>
          <Card withBorder radius="md" p="md" h="100%">
            <Group justify="space-between" mb={4}>
              <div>
                <Title order={5}>Recent trends</Title>
                <Text size="xs" c="dimmed" data-testid="ov-trend-window">Cold block and TE setpoint · °C · {windowLabel}{saved ? ` · saved run ${run?.run_id}` : ''}</Text>
              </div>
              {!saved && <SegmentedControl size="xs" aria-label="Time window" data={WINDOWS} value={String(seconds)} onChange={(v) => setSeconds(Number(v))} />}
            </Group>
            <LabChart testId="ov-chart-temperature" times={times} from={from} to={to} axis={saved ? 'elapsed' : 'ago'} marker={at} series={[
              { label: COLD_BLOCK_SHORT, color: '#257de0', values: series(history, 'te_control_temp_c') },
              { label: 'TE setpoint', color: '#f47230', dashed: true, values: series(history, 'te_setpoint_c') },
            ]} />
            <Text size="xs" c="dimmed">Shaded spans have no valid sample; the line is not drawn across them.</Text>
            <Group gap="md" mt={6}>
              <Anchor component={Link} to={linkTo('/thermal')} size="sm" fw={600} data-testid="ov-trend-thermal">Open Thermal & Pressure →</Anchor>
              <Anchor component={Link} to={linkTo('/hydrodynamics')} size="sm" fw={600} data-testid="ov-trend-hydro">Pump & flow trends →</Anchor>
            </Group>
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 4 }}>
          <Card withBorder radius="md" p="md" h="100%" data-testid="alerts-panel">
            <Title order={5} mb="xs">Needs attention</Title>
            <Stack gap="xs">
              {items.length === 0 && <Text size="sm" c="dimmed" data-testid="alerts-none">Nothing needs attention.</Text>}
              {items.map((a) => (
                <div key={a.id} data-testid={`attention-${a.id}`} data-level={a.level} style={{ borderLeft: `3px solid var(--mantine-color-${LEVEL_COLOR[a.level]}-6)`, paddingLeft: 8 }}>
                  <Text size="sm" fw={600}>{a.title}</Text>
                  <Group justify="space-between" wrap="nowrap" gap="xs">
                    <Text size="xs" c="dimmed">{a.detail}</Text>
                    <Anchor component={Link} to={linkTo(a.to, a.at)} size="xs" style={{ whiteSpace: 'nowrap' }}>{a.label} →</Anchor>
                  </Group>
                </div>
              ))}
              {!saved && (
                <Group justify="space-between" wrap="nowrap" gap="xs" data-testid="ov-sources">
                  <Text size="xs" c="dimmed">Sources {names.length ? names.join(' · ') : 'none connected'}</Text>
                  <Anchor component={Link} to="/status" size="xs" style={{ whiteSpace: 'nowrap' }}>System Status →</Anchor>
                </Group>
              )}
            </Stack>
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder radius="md" p="md" h="100%" data-testid="ov-events">
            <Title order={5} mb="xs">Recent run events</Title>
            {!run ? <Text size="sm" c="dimmed">No run selected.</Text> : events.length === 0 ? <Text size="sm" c="dimmed">No events recorded yet.</Text> : (
              <Stack gap={6}>
                {events.map((e) => {
                  const l = eventLine(e, run);
                  return (
                    <Group key={e.id} gap="sm" wrap="nowrap" data-testid="ov-event" data-kind={e.kind}>
                      <Anchor component={Link} to={linkTo('/thermal', Date.parse(e.ts_utc) / 1000)} size="xs" ff="monospace" w={64} data-testid="ov-event-link"
                        title="Show this moment on Thermal & Pressure">{l.t}</Anchor>
                      <Text size="sm">{l.text}{l.detail ? <Text span size="xs" c="dimmed"> · {l.detail}</Text> : null}</Text>
                    </Group>
                  );
                })}
              </Stack>
            )}
            <Anchor component={Link} to={run ? `/experiments/${encodeURIComponent(run.run_id)}?tab=log` : '/experiments'} size="sm" fw={600} mt="sm" display="block">Open Experimental Portal →</Anchor>
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Evidence run={run} />
        </Grid.Col>
      </Grid>
    </Stack>
  );
}
