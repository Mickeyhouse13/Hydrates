/** Overview dashboard — key indicators at a glance. The Lab Controller bench gets its own layout (BenchOverview);
 * simulation and imported data keep the rail-temperature / pressure view below. */
import { channelLabel } from '../constants/channels';
import { Grid, Card, Title, Text, Group, Stack, Badge, Anchor } from '@mantine/core';
import { Link } from 'react-router-dom';
import { SampleDisplay } from '../components/SampleDisplay';
import { BenchOverview } from '../components/overview/BenchOverview';
import { TimeChart } from '../components/TimeChart';
import type { Series } from '../components/TimeChart';
import type { TelemetryFrame, InstrumentStatus } from '../types';
import { useEffect, useMemo, useState } from 'react';
import { framesInRunWindow } from '../utils/runWindow';
import { get } from '../utils/api';
import type { LabRun } from '../types/runControl';
import type { SourceData } from '../hooks/useSourceData';
import type { Transport } from '../types/setup';
import { useMonitorData, useMonitorParams } from '../hooks/useMonitorData';
import { MonitorBar } from '../components/monitor/MonitorBar';
import { MonitorChart } from '../components/monitor/MonitorChart';
import { usePlanTracking } from '../hooks/usePlanTracking';
import { comparePlan } from '../utils/planTracking';
import { deriveAlerts, detectGaps, formatX } from '../utils/monitor';

const TEMP_SERIES: Series[] = [
  { label: 'T rail', unit: '°C', color: '#e03131', channel: 't_rail_c' },
  { label: 'T eq', unit: '°C', color: '#1c7ed6', channel: 't_eq_c' },
];
const PRESSURE_SERIES: Series[] = [
  { label: 'P upstream', unit: 'bar', color: '#f08c00', channel: 'p_up_bar' },
  { label: 'dP', unit: 'mbar', color: '#ae3ec9', channel: 'dp_mbar' },
];

interface Props {
  frames: TelemetryFrame[];
  mode: string;
  /** shared run context (Protocols & Run Control) */
  run?: LabRun | null;
  source: SourceData;
  transport: Transport;
}

const STATE_COLOR: Record<string, string> = { not_started: 'gray', running: 'green', paused: 'orange', ended: 'blue', interrupted: 'red' };
const TRANSPORT_COLOR: Record<string, string> = { connected: 'green', connecting: 'yellow', disconnected: 'red' };
const FRESH_COLOR: Record<string, string> = { receiving: 'green', waiting: 'yellow', stalled: 'red', loaded: 'blue', loading: 'gray', error: 'red', 'no-source': 'gray' };

export function Overview(props: Props) {
  if (props.source.mode === 'LAB_CONTROLLER') {
    return (
      <Stack gap="md">
        <Title order={3}>Overview</Title>
        <BenchOverview run={props.run ?? null} source={props.source} transport={props.transport} />
      </Stack>
    );
  }
  return <SourceOverview {...props} />;
}

function SourceOverview({ frames: allFrames, run: ctxRun, source, transport }: Props) {
  const [params, update] = useMonitorParams();
  const data = useMonitorData(source, ctxRun ?? null, params);
  const run = data.run;
  const windowed = params.only;
  const [nowMs, setNowMs] = useState(0);
  useEffect(() => {
    const tick = () => setNowMs(Date.now());
    tick();
    const id = setInterval(tick, 1000);
    return () => clearInterval(id);
  }, []);
  const gaps = useMemo(() => detectGaps(data.points), [data.points]);
  const tracked = usePlanTracking(data.key);
  const planCmp = useMemo(() => comparePlan(tracked.tracking, data.points, data.basis, data.pressureBasis), [tracked.tracking, data.points, data.basis, data.pressureBasis]);
  const alerts = useMemo(() => deriveAlerts({ run, points: data.points, basis: data.basis, transport, sourceStatus: source.status, plan: planCmp, nowMs }),
    [run, data.points, data.basis, transport, source.status, planCmp, nowMs]);
  const lastPoint = data.points.at(-1) ?? null;
  const step = run?.protocol ? run.protocol.steps[run.protocol.current_index] : null;
  const imported = (data.review ? data.sourceMode : source.mode) === 'CSV_IMPORT';
  const ageS = !data.review && source.lastArrivalMs !== null && nowMs ? Math.max(0, Math.round((nowMs - source.lastArrivalMs) / 1000)) : null;
  const frames = useMemo(() => (windowed ? framesInRunWindow(allFrames, run) : allFrames), [allFrames, run, windowed]);
  const [instruments, setInstruments] = useState<InstrumentStatus[]>([]);
  const latest = frames.length > 0 ? frames[frames.length - 1] : null;

  useEffect(() => {
    get<{ mode: string; instruments: InstrumentStatus[] }>('/api/instruments').then((r) => setInstruments(r.instruments)).catch(() => {});
  }, []);

  return (
    <Stack gap="md">
      <Title order={3}>Overview</Title>
      <MonitorBar data={data} params={params} onOnly={(v) => update({ only: v })} here="/" />

      <Card withBorder p="sm" data-testid="run-status-panel">
        <Group gap="xl" align="flex-start" wrap="wrap">
          <div><Text size="xs" c="dimmed">Run</Text><Text fw={700} data-testid="status-run-id">{run ? run.run_id : 'none selected'}</Text></div>
          <div><Text size="xs" c="dimmed">State</Text>{run ? <Badge color={STATE_COLOR[run.status]} variant="light" data-testid="status-run-state">{run.status.replace('_', ' ')}</Badge> : <Text>—</Text>}</div>
          <div><Text size="xs" c="dimmed">Protocol step</Text><Text data-testid="status-step">{step ? `${(run!.protocol!.current_index) + 1}. ${step.title}` : run?.protocol ? 'complete' : '—'}</Text></div>
          <div><Text size="xs" c="dimmed">Source revision (bound)</Text><Text data-testid="status-revision">{run ? `${run.source.bound_revision} · ${run.source.label}` : source.revision !== null ? `${source.revision} (active)` : '—'}</Text></div>
          <div><Text size="xs" c="dimmed">Rail temperature</Text><Text fw={700} data-testid="status-t">{lastPoint?.tC != null ? `${lastPoint.tC.toFixed(2)} °C` : '—'}</Text></div>
          <div><Text size="xs" c="dimmed">Upstream pressure</Text><Text fw={700} data-testid="status-p">{lastPoint?.pBar != null ? `${lastPoint.pBar.toFixed(2)} bar${data.pressureBasis === 'absolute' || data.pressureBasis === 'gauge' ? ` ${data.pressureBasis}` : ' (basis unknown)'}` : '—'}</Text></div>
        </Group>
        <Group gap="xs" mt="xs" data-testid="status-badges">
          {!data.review && <Badge variant="outline" color={TRANSPORT_COLOR[transport]} data-testid="status-transport">Stream: {transport}</Badge>}
          {!data.review && !imported && <Badge variant="outline" color={FRESH_COLOR[source.status]} data-testid="status-freshness">Samples: {source.status}{ageS !== null ? ` (${ageS} s ago)` : ''}</Badge>}
          {(imported || data.review) && <Badge variant="outline" color={data.state === 'ready' ? 'blue' : data.state === 'unavailable' ? 'red' : 'gray'} data-testid="status-availability">
            {data.review ? 'Saved record' : 'Imported data'}: {data.state === 'ready' ? `${data.points.length} samples available` : data.state === 'unavailable' ? 'unavailable' : data.state === 'loading' ? 'loading' : 'no eligible samples'}</Badge>}
          <Text size="xs" c="dimmed" data-testid="status-latest">
            {lastPoint ? `Latest sample observed ${formatX(lastPoint.x, data.basis)}${lastPoint.recvMs !== null ? `, received ${new Date(lastPoint.recvMs).toISOString().slice(11, 19)}Z` : ''}`
              : data.sourceMode === 'LAB_CONTROLLER' ? 'No rail temperature or pressure from this source; its readings are in the Lab Controller card below' : 'No sample yet'}
            {gaps.length ? ` · ${gaps.length} data gap${gaps.length > 1 ? 's' : ''}` : ''}
          </Text>
        </Group>
      </Card>

      {planCmp && (
        <Card withBorder p="sm" data-testid="plan-compare" data-state={planCmp.state} data-plan-revision={planCmp.planRevision}>
          <Text fw={600} size="sm" mb={4}>Plan comparison <Text span size="xs" c="dimmed">(plan tracked for this run; a comparison, not a safety limit)</Text></Text>
          {planCmp.state === 'ok' ? (
            <Text size="xs" data-testid="plan-compare-values" data-dt={planCmp.dT?.toFixed(3) ?? ''} data-dp={planCmp.dP?.toFixed(3) ?? ''} data-step={planCmp.stepName}>
              {planCmp.stepName} · {planCmp.elapsedMin.toFixed(1)} of {planCmp.totalMin.toFixed(1)} min — rail temperature {planCmp.dT === null ? 'n/a' : `${planCmp.dT >= 0 ? '+' : ''}${planCmp.dT.toFixed(2)} K`} from plan (±{planCmp.tolT} K),
              upstream pressure {planCmp.dP === null ? 'n/a' : `${planCmp.dP >= 0 ? '+' : ''}${planCmp.dP.toFixed(2)} bar`} from plan (±{planCmp.tolP} bar).
              {planCmp.pressureNote ? ` ${planCmp.pressureNote}` : ''}
            </Text>
          ) : <Text size="xs" c="dimmed" data-testid="plan-compare-unavailable">{planCmp.reason}</Text>}
        </Card>
      )}

      <Card withBorder p="sm" data-testid="alerts-panel">
        <Text fw={600} size="sm" mb={4}>Alerts</Text>
        {alerts.length === 0 ? <Text size="xs" c="dimmed" data-testid="alerts-none">No alerts.</Text> : alerts.map((a) => (
          <Group key={a.id} gap="xs" wrap="nowrap" data-testid={`alert-${a.id.split('-')[0]}`} data-level={a.level}>
            <Badge size="sm" color={a.level === 'error' ? 'red' : a.level === 'warning' ? 'yellow' : 'blue'} variant="light">{a.title}</Badge>
            <Text size="xs">{a.detail}</Text>
            <Anchor component={Link} to={a.to} size="xs" data-testid="alert-link" style={{ whiteSpace: 'nowrap' }}>Open chart</Anchor>
          </Group>))}
      </Card>

      {data.review ? (
        <>
          <Text size="xs" c="dimmed" data-testid="run-window-info" data-count={data.points.length} data-review="true"
            data-revisions={[...new Set(data.points.map((p) => p.rev ?? 'none'))].sort().join(',')}
            data-first-ms={data.points[0]?.obsMs != null ? Math.round(data.points[0].obsMs) : ''} data-last-ms={lastPoint?.obsMs != null ? Math.round(lastPoint.obsMs) : ''}>
            Showing {data.points.length} samples of the saved record{run ? ` of run ${run.run_id} (source revision ${run.source.bound_revision})` : ''}.
          </Text>
          {data.state === 'ready' && (
            <Grid>
              {([['tC', 'Rail temperature', '°C', '#e03131'], ['pBar', 'Upstream pressure', 'bar', '#1971c2']] as const).map(([ch, label, unit, color]) => (
                <Grid.Col key={ch} span={{ base: 12, md: 6 }}>
                  <Card withBorder p="sm">
                    <MonitorChart testId={`overview-${ch}`} points={data.points} channel={ch} label={label} unit={unit} color={color} basis={data.basis}
                      xRange={null} cursorX={null} selection={null} gaps={gaps} bands={[]} height={180} onPick={() => {}} onSpan={() => {}} />
                  </Card>
                </Grid.Col>
              ))}
            </Grid>
          )}
        </>
      ) : (
        <>
        <Text size="xs" c="dimmed" data-testid="run-window-info" data-count={frames.length}
          data-revisions={[...new Set(frames.map((f) => f.config_revision ?? 'none'))].sort().join(',')}
          data-first-ms={frames.length && frames[0].sampled_wall_unix_s != null ? Math.round(frames[0].sampled_wall_unix_s * 1000) : ''}
          data-last-ms={frames.length && frames[frames.length - 1].sampled_wall_unix_s != null ? Math.round(frames[frames.length - 1].sampled_wall_unix_s! * 1000) : ''}>
          {windowed && run?.started_utc
            ? (frames.length === 0 ? `No samples of run ${run.run_id}'s source revision in its window yet.` : `Showing ${frames.length} samples of run ${run.run_id}'s window`)
            : `Showing ${frames.length} samples (all data)`}
        </Text>

        {/* Key values */}
        <Grid>
          {['t_rail_c', 'p_up_bar', 'dp_mbar', 'q_ch4_sccm', 'q_h2o_ul_min'].map((ch) => {
            const sample = latest?.values[ch] ?? null;
            return (
              <Grid.Col key={ch} span={{ base: 6, sm: 4, md: 2 }}>
                <SampleDisplay
                  sample={sample}
                  label={channelLabel(ch)}
                />
              </Grid.Col>
            );
          })}
        </Grid>

        {/* Charts */}
        <Grid>
          <Grid.Col span={{ base: 12, md: 6 }}>
            <Card withBorder p="sm">
              <TimeChart frames={frames} series={TEMP_SERIES} title="Temperature" />
            </Card>
          </Grid.Col>
          <Grid.Col span={{ base: 12, md: 6 }}>
            <Card withBorder p="sm">
              <TimeChart frames={frames} series={PRESSURE_SERIES} title="Pressure" />
            </Card>
          </Grid.Col>
        </Grid>

        </>
      )}

      {/* Instrument status */}
      <Card withBorder p="sm">
        <Title order={5} mb="xs">Instruments</Title>
        <Group gap="sm" wrap="wrap">
          {instruments.map((st) => (
            <Badge
              key={st.id}
              color={st.state === 'connected' ? 'green' : ['simulated', 'replay'].includes(st.state) ? 'blue' : 'red'}
              variant="light"
              size="lg"
            >
              {st.name}: {st.state}
            </Badge>
          ))}
          {instruments.length === 0 && (
            <Text size="sm" c="dimmed">Loading instrument status…</Text>
          )}
        </Group>
      </Card>
    </Stack>
  );
}
