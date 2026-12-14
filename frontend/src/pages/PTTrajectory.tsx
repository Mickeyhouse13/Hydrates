/** P-T Trajectory — the hydrate-formation pressure-temperature path against the phase boundary.
 *
 * Shows the planned trajectory ("recipe") with live setpoint tracking against measured/simulated
 * telemetry: P-T phase diagram with the region where hydrate is thermodynamically favored, live trace, step clock, deviation
 * and subcooling read-outs, time series and a CSV export.
 *
 * PLANNING / MONITORING ONLY. This page never commands the TEC, pumps or back-pressure regulator;
 * "setpoint" here is the plan's target that the operator or the independent controllers pursue. */
import { useAuth } from '../hooks/auth';
import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Stack, Title, Text, Card, Group, Badge, Alert, Grid, SimpleGrid, SegmentedControl, Button, NumberInput,
  Table, Progress, TextInput, ActionIcon, Tooltip, Accordion,
} from '@mantine/core';
import { Link } from 'react-router-dom';
import { Slider } from '@mantine/core';
import { IconAlertTriangle, IconPlayerPlay, IconPlayerPause, IconRefresh, IconDownload, IconPlus, IconTrash } from '@tabler/icons-react';
import { SimpleChart, type ChartSeries } from '../components/SimpleChart';
import type { Mode } from '../types';
import type { SourceData } from '../hooks/useSourceData';
import { MonitorBar } from '../components/monitor/MonitorBar';
import { useMonitorData, useMonitorParams } from '../hooks/useMonitorData';
import { formatX, pointsFromSamples, type Basis } from '../utils/monitor';
import { usePlanTracking } from '../hooks/usePlanTracking';
import { usePtStages } from '../hooks/usePtStages';
import { useEquilibrium } from '../hooks/useEquilibrium';
import { PtStagePath } from '../components/run/PtStagePath';
import { runApi } from '../utils/runControlApi';
import { comparePlan } from '../utils/planTracking';
import { portalApi } from '../utils/portalApi';
import { inRunWindowMs, samplesInRunWindow } from '../utils/runWindow';
import type { LabRun } from '../types/runControl';
import {
  PAPER_PLAN, CAPILLARY_PLAN, totalMinutes, setpointAt, samplePlan,
  trackStatus, buildTrajectoryCsv, type PlanStep, type TrackStatus,
} from '../utils/ptPlan';

interface Props {
  /** the shared normalized data path (Instrument Setup's active configuration) */
  source: SourceData;
  runId: string | null;
  mode: Mode;
  /** shared run context; its bound source revision is what the run's data comes from */
  run?: LabRun | null;
}

interface Rec {
  wall: number;
  elapsedMin: number;
  running: boolean;
  tC: number;
  pBar: number;
  spT: number | null;
  spP: number | null;
  stepName: string;
  runId: string | null;
  /** source configuration revision the sample belongs to (never mix revisions inside a run's view) */
  rev?: number | null;
  /** the sample's own observation time on the shared monitoring axis (see utils/monitor): never the plan clock */
  x?: number | null;
  obsMs?: number | null;
}

const STATUS_COLOR: Record<TrackStatus, string> = { 'on-track': 'green', warning: 'yellow', out: 'red' };
const MAX_REC = 6000;

const fmt = (v: number | null, d = 2) => (v === null || !Number.isFinite(v) ? '—' : v.toFixed(d));

function Kpi({ label, value, unit, sub, badge }: { label: string; value: string; unit?: string; sub?: string; badge?: { text: string; color: string } }) {
  return (
    <Card withBorder p="sm" data-testid={`kpi-${label.toLowerCase().replace(/[^a-z]+/g, '-')}`}>
      <Text size="xs" c="dimmed" tt="uppercase" fw={600}>{label}</Text>
      <Group gap={4} align="baseline">
        <Text size="xl" fw={700}>{value}</Text>
        {unit && <Text size="xs" c="dimmed">{unit}</Text>}
      </Group>
      {badge ? <Badge size="xs" color={badge.color} variant="light">{badge.text}</Badge> : <Text size="xs" c="dimmed">{sub ?? ' '}</Text>}
    </Card>
  );
}

export function PTTrajectory({ source, runId, mode, run: ctxRun = null }: Props) {
  const [params, updateParams] = useMonitorParams();
  const data = useMonitorData(source, ctxRun, params);
  const run = data.run;
  const tracked = usePlanTracking(data.key);   // the plan saved WITH the run (server-stored); the page's rehearsal plan below is separate and local
  const [preset, setPreset] = useState<string>('paper');
  const [plan, setPlan] = useState<PlanStep[]>(PAPER_PLAN);
  const [running, setRunning] = useState(false);
  const [speed, setSpeed] = useState<number>(1);
  const [elapsedMin, setElapsedMin] = useState<number>(0);
  const [tolT, setTolT] = useState<number>(0.5);
  const [tolP, setTolP] = useState<number>(2);
  const [rec, setRec] = useState<Rec[]>([]);
  const [pend, setPend] = useState<number | null>(null);   // slider position while the address catches up
  const windowed = params.only;

  const latest = source.latest;
  const isCsv = source.mode === 'CSV_IMPORT';
  const review = data.review;
  const isStatic = isCsv || review;
  const gas = run ? run.meta?.gas ?? '' : 'CH4';                                  // with no run the page rehearses the methane plans
  const eq = useEquilibrium(gas);
  const stages = usePtStages(data.key);
  const basisOk = review ? data.pressureBasis === 'absolute' : (source.active?.config.equilibrium_gate.usable ?? false);   // equilibrium needs a known absolute basis
  const eqOk = basisOk && eq !== null;
  const eqReason = basisOk ? `No hydrate equilibrium curve is available for this run's gas (${gas || 'not recorded'}), so none is drawn.` : review ? `The saved run's pressure basis is ${data.pressureBasis ?? 'unknown'}; the equilibrium curve needs a known absolute pressure.` : (source.active?.config.equilibrium_gate.reason ?? '');
  const latestRef = useRef(latest);
  useEffect(() => { latestRef.current = latest; });
  const windowSamples = useMemo(() => (windowed ? samplesInRunWindow(source.samples, run) : source.samples), [windowed, source.samples, run]);
  const csvRec = useMemo<Rec[]>(() => {
    if (review) {                                                  // a saved run opened from the portal: its own record, not the active source
      const tr = tracked.tracking;                                 // setpoints come from the plan SAVED with the run, never the page's plan
      const savedPlan = tr ? tr.plan.map((s) => ({ ...s, note: s.note ?? '' })) : null;
      const sameAxis = tr ? (tr.time_basis === 'source_timestamp' ? 'timestamp' : 'elapsed') === data.basis : false;
      return data.points.filter((pt) => pt.tC !== null && pt.pBar !== null).map((pt) => {
        const e = (pt.elapsedS ?? 0) / 60;
        const spn = savedPlan && tr && sameAxis ? setpointAt(savedPlan, (pt.x - tr.origin_x) / 60) : null;
        return { wall: pt.obsMs ?? 0, elapsedMin: e, running: true, tC: pt.tC!, pBar: pt.pBar!, spT: spn?.tC ?? null, spP: spn?.pBar ?? null,
          stepName: spn && savedPlan ? savedPlan[spn.stepIndex].name : '', runId: run?.run_id ?? null, rev: pt.rev, x: pt.x, obsMs: pt.obsMs };
      });
    }
    if (!isCsv) return [];
    const xs = pointsFromSamples(windowSamples, run).points;
    return windowSamples.map((x, i) => {
      const e = (x.elapsed_s ?? 0) / 60;
      const spn = setpointAt(plan, e);
      return { wall: x.source_timestamp_utc ? Date.parse(x.source_timestamp_utc) : 0, elapsedMin: e, running: true, tC: x.rail_temperature_c,
        pBar: x.upstream_pressure_bar, spT: spn?.tC ?? null, spP: spn?.pBar ?? null, stepName: spn ? plan[spn.stepIndex].name : '', runId: null, rev: x.config_revision,
        x: xs[i]?.x ?? null, obsMs: xs[i]?.obsMs ?? null };
    });
  }, [review, isCsv, data.points, data.basis, windowSamples, plan, run, tracked.tracking]);
  const planRef = useRef(plan);
  useEffect(() => { planRef.current = plan; });
  const reviewRef = useRef(review);
  const runRef = useRef(run);
  useEffect(() => { reviewRef.current = review; runRef.current = run; });
  const lastTick = useRef<number | null>(null);   // set when the clock is started or reset

  // 1 Hz clock: advance plan time (when running) and record the trajectory
  useEffect(() => {
    const id = setInterval(() => {
      const now = performance.now();
      const dtMin = ((now - (lastTick.current ?? now)) / 60000) * speed;
      lastTick.current = now;
      setElapsedMin((e) => (running ? Math.min(e + dtMin, totalMinutes(planRef.current)) : e));
      const f = latestRef.current;
      if (!f || isCsv || reviewRef.current) return;
      const tC = f.rail_temperature_c, pBar = f.upstream_pressure_bar;
      const px = pointsFromSamples([f], runRef.current).points[0];
      setRec((r) => {
        const e = running ? Math.min((r.at(-1)?.elapsedMin ?? 0) + dtMin, totalMinutes(planRef.current)) : (r.at(-1)?.elapsedMin ?? 0);
        const sp = setpointAt(planRef.current, e);
        const next = [...r, { wall: Date.now(), elapsedMin: e, running, tC, pBar, spT: sp?.tC ?? null, spP: sp?.pBar ?? null, stepName: sp ? planRef.current[sp.stepIndex].name : '', runId, rev: f.config_revision, x: px?.x ?? null, obsMs: px?.obsMs ?? null }];
        return next.length > MAX_REC ? next.slice(next.length - MAX_REC) : next;
      });
    }, 1000);
    return () => clearInterval(id);
  }, [running, speed, isCsv, runId]);

  const total = totalMinutes(plan);
  const recView = useMemo(() => (windowed && run?.started_utc ? rec.filter((r) => r.runId === runId && r.rev === run.source.bound_revision && inRunWindowMs(r.wall, run)) : rec), [rec, windowed, run, runId]);
  const series = isStatic ? csvRec : recView;
  const runRec = isStatic ? csvRec : recView.filter((r) => r.running || r.elapsedMin > 0);
  const lastRec = review ? (csvRec.at(-1) ?? null) : null;

  // The plan clock and the current step follow the clock (or the latest sample for a static record), never the time cursor.
  const sp = setpointAt(plan, review ? (lastRec?.elapsedMin ?? 0) : isCsv ? (latest?.elapsed_s ?? 0) / 60 : elapsedMin);
  const latestT = review ? (lastRec?.tC ?? null) : latest ? latest.rail_temperature_c : null;
  const latestP = review ? (lastRec?.pBar ?? null) : latest ? latest.upstream_pressure_bar : null;

  // Time cursor: inspect one recorded sample. Only the measured values below follow it.
  const cursorX = params.at;
  let ci = -1;
  if (cursorX !== null) {
    let best = Infinity;
    runRec.forEach((r, i) => { if (r.x != null && Math.abs(r.x - cursorX) < best) { best = Math.abs(r.x - cursorX); ci = i; } });
  }
  const cur = ci >= 0 ? runRec[ci] : null;
  const tC = cur ? cur.tC : latestT;
  const pBar = cur ? cur.pBar : latestP;
  const spT = cur ? cur.spT : sp?.tC ?? null;
  const spP = cur ? cur.spP : sp?.pBar ?? null;
  const dT = tC !== null && spT !== null ? tC - spT : null;
  const dP = pBar !== null && spP !== null ? pBar - spP : null;
  const stT = trackStatus(dT, tolT), stP = trackStatus(dP, tolP);
  const teq = eqOk && pBar !== null ? eq.teq(pBar) : null;                              // null outside the curve's pressure range
  const sub = teq !== null && tC !== null ? teq - tC : null;
  const inZone = sub !== null ? sub > 0 : null;
  const basis: Basis = data.basis;
  // The plan the operator explicitly tracks for this run (server-stored). The rehearsal clock above is separate and local.
  const { canWrite } = useAuth();
  const trackCmp = useMemo(() => comparePlan(tracked.tracking, data.points, basis, data.pressureBasis), [tracked.tracking, data.points, basis, data.pressureBasis]);
  const [trackMsg, setTrackMsg] = useState<string | null>(null);
  const importedRun = data.sourceMode === 'CSV_IMPORT';
  const startTracking = async () => {
    if (!data.key) return;
    const origin = importedRun ? (cur?.x ?? null) : null;
    if (importedRun && origin === null) { setTrackMsg('Choose the sample that is the plan start with the time cursor first; imported times are never guessed.'); return; }
    const r = await portalApi.startPlanTracking(data.key, { request_id: `plan-${data.key}-${Date.now()}`, plan, plan_name: preset, tol_t: tolT, tol_p: tolP,
      time_basis: basis, ...(origin !== null ? { origin_x: origin } : {}), source_revision: run?.source.bound_revision ?? null });
    setTrackMsg(r.ok ? null : r.error.error);
    if (r.ok) tracked.reload();
  };
  const stopTracking = async () => {
    if (!data.key) return;
    const r = await portalApi.stopPlanTracking(data.key);
    setTrackMsg(r.ok ? null : r.error.error);
    tracked.reload();
  };
  const cursorLabel = cur && cur.x != null ? formatX(cur.x, basis) : null;

  const prof = useMemo(() => samplePlan(plan, 300), [plan]);
  const stepBounds = useMemo(() => {
    return plan.reduce<{ a: number; b: number }[]>((out, s) => { const a = out.length ? out[out.length - 1].b : 0; out.push({ a, b: a + s.minutes }); return out; }, []);
  }, [plan]);

  // plan path in the P-T plane: start/end of each step
  const planPath = useMemo(() => {
    const x: number[] = [], y: number[] = [];
    plan.forEach((s, i) => {
      if (i === 0) { x.push(s.t0C); y.push(s.p0Bar); }
      x.push(s.t1C); y.push(s.p1Bar);
    });
    return { x, y };
  }, [plan]);

  const trace = series.slice(-1500);
  const diagram: ChartSeries[] = [
    ...(eqOk ? [
      { label: 'Hydrate thermodynamically favored', x: eq.tC, y: eq.pBar, color: '#1c7ed6', style: 'area' as const },
      { label: eq.label, x: eq.tC, y: eq.pBar, color: '#212529' },
    ] : []),
    { label: 'Planned path', x: planPath.x, y: planPath.y, color: '#1c7ed6', style: 'dashed' },
    { label: 'Measured trace', x: trace.map((r) => r.tC), y: trace.map((r) => r.pBar), color: '#e03131' },
  ];
  if (sp) diagram.push({ label: 'Setpoint now', x: [sp.tC], y: [sp.pBar], color: '#1c7ed6', style: 'points' });
  if (tC !== null && pBar !== null) diagram.push({ label: cur ? 'Measured at cursor' : 'Measured now', x: [tC], y: [pBar], color: '#e03131', style: 'points' });
  const allT = [...(eqOk ? eq.tC : []), ...planPath.x, ...trace.map((r) => r.tC)];
  const allP = [...planPath.y, ...trace.map((r) => r.pBar)];

  const tSeries: ChartSeries[] = [
    { label: 'Planned T', x: prof.min, y: prof.tC, color: '#1c7ed6', style: 'dashed' },
    { label: 'Measured T', x: runRec.map((r) => r.elapsedMin), y: runRec.map((r) => r.tC), color: '#e03131' },
  ];
  const pSeries: ChartSeries[] = [
    { label: 'Planned P', x: prof.min, y: prof.pBar, color: '#1c7ed6', style: 'dashed' },
    { label: 'Measured P', x: runRec.map((r) => r.elapsedMin), y: runRec.map((r) => r.pBar), color: '#e03131' },
  ];

  const choosePreset = (v: string) => {
    setPreset(v);
    if (v === 'paper') setPlan(PAPER_PLAN);
    else if (v === 'capillary') setPlan(CAPILLARY_PLAN);
    setElapsedMin(0); setRunning(false);
  };
  const edit = (i: number, patch: Partial<PlanStep>) => {
    setPreset('custom');
    setPlan((p) => p.map((s, k) => (k === i ? { ...s, ...patch } : s)));
  };
  const reset = () => { setRunning(false); setElapsedMin(0); setRec([]); lastTick.current = performance.now(); };
  const toggle = () => { lastTick.current = performance.now(); setRunning((r) => !r); };

  const exportCsv = () => {
    const planName = { paper: 'Yin 2018 (7 steps)', capillary: 'Capillary demo', custom: 'Custom' }[preset] ?? preset;
    const tr = tracked.tracking;
    // A saved run exports ITS OWN plan, tolerances, source revision and pressure basis, whatever plan the page holds or source is active now.
    const csv = review && run ? buildTrajectoryCsv(series, {
      mode: 'SAVED_RUN', planName: tr ? (tr.plan_name ?? 'unnamed plan') : 'none saved with this run', plan: tr ? tr.plan.map((s) => ({ ...s, note: s.note ?? '' })) : [],
      tolTK: tr?.tol_t ?? null, tolPBar: tr?.tol_p ?? null, speed: null, subcooling: data.pressureBasis === 'absolute' && eq !== null, equilibrium: eq ?? undefined,
      source: { runId: run.run_id, experimentId: run.experiment_id ?? null, mode: data.sourceMode ?? run.source.mode, revision: run.source.bound_revision,
        filename: run.source.filename, pressureBasis: data.pressureBasis ?? run.source.pressure_basis },
    }) : buildTrajectoryCsv(series, {
      mode, planName, plan, tolTK: tolT, tolPBar: tolP, speed, subcooling: eqOk, equilibrium: eq ?? undefined,
      source: { runId, experimentId: run?.experiment_id ?? null, mode: source.mode ?? 'NONE', revision: source.revision, filename: source.filename, pressureBasis: source.active?.config.pressure_basis ?? null },
    });
    const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }));
    const a = document.createElement('a');
    a.href = url; a.download = review && run ? `pt_trajectory_${run.run_id}.csv` : `pt_trajectory_${mode.toLowerCase()}.csv`; a.click();
    URL.revokeObjectURL(url);
  };

  const step = sp ? plan[sp.stepIndex] : null;
  const fmtDur = (m: number) => (m >= 120 ? `${(m / 60).toFixed(1)} h` : m >= 2 ? `${m.toFixed(0)} min` : `${(m * 60).toFixed(0)} s`);

  const rehearsal = (
    <>
      <SimpleGrid cols={{ base: 2, sm: 3, lg: 6 }}>
        <Kpi label="T rail" value={fmt(tC)} unit="°C" sub={`setpoint ${fmt(spT)} °C`} />
        <Kpi label="ΔT vs plan" value={fmt(dT)} unit="K" badge={stT ? { text: `${stT} (±${tolT} K)`, color: STATUS_COLOR[stT] } : undefined} />
        <Kpi label="P upstream" value={fmt(pBar)} unit="bar" sub={`setpoint ${fmt(spP, 1)} bar`} />
        <Kpi label="ΔP vs plan" value={fmt(dP)} unit="bar" badge={stP ? { text: `${stP} (±${tolP} bar)`, color: STATUS_COLOR[stP] } : undefined} />
        <Kpi label="Subcooling" value={fmt(sub)} unit="K" sub={teq !== null ? `T_eq ${fmt(teq)} °C @ P (${gas})` : ' '} />
        <Kpi label="Phase region" value={inZone === null ? '—' : inZone ? 'Inside' : 'Outside'} sub={eqOk ? (pBar !== null && teq === null ? 'pressure outside the curve\'s range' : 'model, not detection') : source.mode === 'LAB_CONTROLLER' && !review ? 'needs a reactor-pressure source' : 'needs absolute pressure basis'}
          badge={inZone === null ? undefined : { text: inZone ? 'hydrate favored' : 'hydrate not favored', color: inZone ? 'blue' : 'gray' }} />
      </SimpleGrid>

      <Card withBorder p="sm" data-testid="pt-cursor-card">
        <Group justify="space-between" mb={4}>
          <Text fw={600} size="sm">Time cursor</Text>
          <Group gap="xs">
            <Button size="compact-xs" variant="light" aria-label="Previous sample" data-testid="pt-cursor-prev" disabled={runRec.length === 0}
              onClick={() => { const i = Math.max(0, (ci < 0 ? runRec.length - 1 : ci) - 1); if (runRec[i]?.x != null) updateParams({ at: runRec[i].x, basis }); }}>‹ Prev</Button>
            <Button size="compact-xs" variant="light" aria-label="Next sample" data-testid="pt-cursor-next" disabled={runRec.length === 0 || ci < 0}
              onClick={() => { const i = Math.min(runRec.length - 1, ci + 1); if (runRec[i]?.x != null) updateParams({ at: runRec[i].x, basis }); }}>Next ›</Button>
            <Button size="compact-xs" variant="subtle" disabled={cur === null} onClick={() => { setPend(null); updateParams({ at: null }); }} data-testid="pt-cursor-latest">Return to latest</Button>
          </Group>
        </Group>
        {runRec.length > 1 && (
          <Slider size="sm" min={0} max={runRec.length - 1} step={1} value={pend !== null && runRec[pend]?.x !== cursorX ? pend : Math.max(ci, 0)} label={null} thumbLabel="Scrub through recorded samples" data-testid="pt-cursor-slider"
            onChange={(i) => { setPend(i); if (runRec[i]?.x != null) updateParams({ at: runRec[i].x, basis }); }} />
        )}
        <Text size="xs" mt={4} data-testid="pt-cursor" data-active={String(cur !== null)} data-x={cur?.x ?? ''} data-t={cur?.tC ?? ''} data-p={cur?.pBar ?? ''} data-index={ci}
          data-obs-ms={cur?.obsMs ?? ''}>
          {cur ? `Inspecting the sample observed ${cursorLabel}${cur.obsMs ? ` (${new Date(cur.obsMs).toISOString()})` : ''}: ${fmt(cur.tC)} °C, ${fmt(cur.pBar)} bar. These values are not the latest; the plan clock and step are unchanged.`
            : 'Showing the latest sample. Move the slider or use Prev / Next to inspect an earlier one.'}
        </Text>
      </Card>

      <Grid>
        <Grid.Col span={{ base: 12, lg: 8 }}>
          <Card withBorder data-testid="pt-diagram" data-point-kind={cur ? 'cursor' : 'latest'} data-point-t={tC ?? ''} data-point-p={pBar ?? ''}>
            <SimpleChart title="P-T phase diagram" series={diagram} xLabel="Temperature (°C)" yLabel="Pressure (bar)"
              xMin={Math.min(0, ...allT)} xMax={Math.max(18, ...allT)} yMin={0} yMax={Math.max(120, ...allP) * 1.05} height={380} />
            <Text size="xs" c="dimmed">
              Hydrate is thermodynamically favored where pressure is above the curve at the given temperature. Blue dashed: planned path. Red: measured trajectory. Circles: setpoint and measurement now.
            </Text>
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, lg: 4 }}>
          <Stack gap="md">
            <Card withBorder>
              <Stack gap="xs">
                <Text fw={600}>Plan clock</Text>
                <SegmentedControl fullWidth size="xs" value={preset} onChange={choosePreset}
                  data={[{ label: 'Yin 2018 (7 steps)', value: 'paper' }, { label: 'Capillary demo', value: 'capillary' }, { label: 'Custom', value: 'custom' }]} />
                <Group gap="xs">
                  <Button size="xs" leftSection={running ? <IconPlayerPause size={14} /> : <IconPlayerPlay size={14} />} onClick={toggle}>
                    {running ? 'Pause' : elapsedMin > 0 ? 'Resume' : 'Start'}
                  </Button>
                  <Button size="xs" variant="light" leftSection={<IconRefresh size={14} />} onClick={reset}>Reset</Button>
                  <Button size="xs" variant="light" leftSection={<IconDownload size={14} />} onClick={exportCsv} disabled={series.length === 0}>CSV</Button>
                </Group>
                <NumberInput size="xs" label="Clock speed (×)" description="1 = real time; use >1 to rehearse a long plan" value={speed}
                  onChange={(v) => setSpeed(Math.min(Math.max(Number(v) || 1, 1), 100000))} min={1} max={100000} />
                <Group grow>
                  <NumberInput size="xs" label="T tolerance (K)" value={tolT} onChange={(v) => setTolT(Number(v) || 0.5)} min={0.05} step={0.1} decimalScale={2} />
                  <NumberInput size="xs" label="P tolerance (bar)" value={tolP} onChange={(v) => setTolP(Number(v) || 2)} min={0.1} step={0.5} decimalScale={1} />
                </Group>
                <Text size="sm" fw={600} data-testid="plan-step" data-step-index={sp?.stepIndex ?? ''}>{step ? step.name : '—'}{sp?.finished ? ' (plan finished)' : ''}</Text>
                <Text size="xs" c="dimmed">{step?.note}</Text>
                <Progress value={total > 0 ? (elapsedMin / total) * 100 : 0} />
                <Text size="xs" c="dimmed" data-testid="plan-clock" data-elapsed-min={elapsedMin.toFixed(3)}>{fmtDur(elapsedMin)} of {fmtDur(total)} plan time</Text>
              </Stack>
            </Card>
            <Card withBorder data-testid="plan-track-card">
              <Stack gap="xs">
                <Text fw={600}>Track this plan for the run</Text>
                <Text size="xs" c="dimmed">Saves this plan, its tolerances and a time origin with the run, so Overview and this page compare the run&apos;s own samples with the same target. The rehearsal clock is never used.</Text>
                {!data.key ? <Text size="xs" data-testid="plan-track-state" data-state="no-run">Select or start a run to track a plan.</Text>
                  : tracked.tracking ? (
                    <>
                      <Text size="xs" data-testid="plan-track-state" data-state="tracking" data-plan-revision={tracked.tracking.plan_revision}>
                        Tracking <b>{tracked.tracking.plan_name ?? 'plan'}</b> (rev {tracked.tracking.plan_revision}), ±{tracked.tracking.tol_t} K / ±{tracked.tracking.tol_p} bar; plan start{' '}
                        {tracked.tracking.origin_kind === 'run_start' ? 'is the run start' : `aligned by the operator at ${formatX(tracked.tracking.origin_x, tracked.tracking.time_basis === 'source_timestamp' ? 'timestamp' : 'elapsed')}`}.
                      </Text>
                      {trackCmp?.state === 'ok' && (
                        <Text size="xs" data-testid="tracked-compare" data-dt={trackCmp.dT?.toFixed(3) ?? ''} data-dp={trackCmp.dP?.toFixed(3) ?? ''} data-step={trackCmp.stepName}>
                          Latest sample · {trackCmp.stepName} · {trackCmp.elapsedMin.toFixed(1)} of {trackCmp.totalMin.toFixed(1)} min — ΔT {trackCmp.dT === null ? 'n/a' : `${trackCmp.dT >= 0 ? '+' : ''}${trackCmp.dT.toFixed(2)} K`}, ΔP {trackCmp.dP === null ? 'n/a' : `${trackCmp.dP >= 0 ? '+' : ''}${trackCmp.dP.toFixed(2)} bar`} from plan.{trackCmp.pressureNote ? ` ${trackCmp.pressureNote}` : ''}
                        </Text>)}
                      {trackCmp?.state === 'unavailable' && <Text size="xs" c="dimmed" data-testid="tracked-unavailable">{trackCmp.reason}</Text>}
                      <Button size="xs" variant="light" color="gray" onClick={stopTracking} disabled={!canWrite} data-testid="plan-track-stop">Stop tracking</Button>
                    </>
                  ) : (
                    <>
                      <Text size="xs" data-testid="plan-track-state" data-state="off">Not tracking. Overview raises no plan alert for this run.</Text>
                      {importedRun && <Text size="xs" c="dimmed">Imported run: the plan start is the sample under the time cursor{cur?.x != null ? ` (${cursorLabel})` : ' (none chosen yet)'}.</Text>}
                      <Button size="xs" onClick={startTracking} disabled={!canWrite} data-testid="plan-track-start">{importedRun ? 'Track plan from the cursor' : 'Track this plan for the run'}</Button>
                    </>)}
                {trackMsg && <Text size="xs" c="red" data-testid="plan-track-error">{trackMsg}</Text>}
              </Stack>
            </Card>
          </Stack>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder>
            <SimpleChart title="Temperature vs plan time" cursor={cur ? { x: cur.elapsedMin, label: cursorLabel ?? undefined } : null} series={tSeries} xLabel="Plan time (min)" yLabel="T rail (°C)" height={260} xMin={0} xMax={Math.max(total, 1)} />
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder>
            <SimpleChart title="Pressure vs plan time" cursor={cur ? { x: cur.elapsedMin, label: cursorLabel ?? undefined } : null} series={pSeries} xLabel="Plan time (min)" yLabel="P upstream (bar)" height={260} xMin={0} xMax={Math.max(total, 1)} />
          </Card>
        </Grid.Col>
      </Grid>

      <Card withBorder>
        <Group justify="space-between" mb="xs">
          <Text fw={600}>Trajectory steps</Text>
          <Button size="xs" variant="light" leftSection={<IconPlus size={14} />}
            onClick={() => { setPreset('custom'); setPlan((p) => [...p, { id: `S${p.length + 1}`, name: `Step ${p.length + 1}`, note: '', t0C: p.at(-1)?.t1C ?? 10, t1C: p.at(-1)?.t1C ?? 10, p0Bar: p.at(-1)?.p1Bar ?? 50, p1Bar: p.at(-1)?.p1Bar ?? 50, minutes: 10 }]); }}>
            Add step
          </Button>
        </Group>
        <Table withTableBorder verticalSpacing={4} style={{ fontSize: 12 }}>
          <Table.Thead>
            <Table.Tr><Table.Th>Step</Table.Th><Table.Th>T start (°C)</Table.Th><Table.Th>T end (°C)</Table.Th><Table.Th>P start (bar)</Table.Th><Table.Th>P end (bar)</Table.Th><Table.Th>Duration (min)</Table.Th><Table.Th /></Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {plan.map((s, i) => {
              const active = sp?.stepIndex === i;
              const num = (k: 't0C' | 't1C' | 'p0Bar' | 'p1Bar' | 'minutes', min?: number) => (
                <NumberInput size="xs" variant="unstyled" value={+s[k].toFixed(2)} min={min}
                  onChange={(v) => edit(i, { [k]: Number(v) || 0 } as Partial<PlanStep>)} decimalScale={2} styles={{ input: { width: 78 } }} />
              );
              return (
                <Table.Tr key={`${s.id}-${i}`} bg={active ? 'var(--mantine-color-blue-light)' : undefined}>
                  <Table.Td><TextInput size="xs" variant="unstyled" value={s.name} onChange={(e) => edit(i, { name: e.currentTarget.value })} aria-label={`Step ${i + 1} name`} />
                    <Text size="xs" c="dimmed">{stepBounds[i] ? `t = ${fmtDur(stepBounds[i].a)} → ${fmtDur(stepBounds[i].b)}` : ''}</Text></Table.Td>
                  <Table.Td>{num('t0C')}</Table.Td><Table.Td>{num('t1C')}</Table.Td>
                  <Table.Td>{num('p0Bar', 0)}</Table.Td><Table.Td>{num('p1Bar', 0)}</Table.Td>
                  <Table.Td>{num('minutes', 0.01)}</Table.Td>
                  <Table.Td>
                    <Tooltip label="Remove step"><ActionIcon variant="subtle" color="red" size="sm" aria-label={`Remove step ${i + 1}`} disabled={plan.length <= 1}
                      onClick={() => { setPreset('custom'); setPlan((p) => p.filter((_, k) => k !== i)); }}><IconTrash size={14} /></ActionIcon></Tooltip>
                  </Table.Td>
                </Table.Tr>
              );
            })}
          </Table.Tbody>
        </Table>
        <Text size="xs" c="dimmed" mt="xs">
          Yin 2018 preset: pressures and temperatures from the paper's Table 2 (water injection 296.2 K, 50/50/30 mL/min for 220/250/44 s); within each step the path is a straight line between the start and end values, which is a simplification of the measured curve. The capillary demo values are illustrative, not qualified operating limits.
        </Text>
      </Card>
    </>
  );
  return (
    <Stack gap="md">
      <Group justify="space-between">
        <Title order={2}>P-T Trajectory &amp; Setpoint Tracking</Title>
        <Group gap="xs">
          <Badge color={mode === 'LIVE' ? 'green' : 'orange'} variant="light">{mode}</Badge>
          <Badge color="gray" variant="outline">monitoring &amp; planning only</Badge>
        </Group>
      </Group>
      <Alert color="yellow" icon={<IconAlertTriangle size={16} />} title="This page does not control any hardware">
        The plan is a target path. It is never sent to the TEC controller, pumps or back-pressure regulator, which run independently with their own interlocks.
        Deviations show how far the instrument is from the plan. The equilibrium curve belongs to the run's gas and is a model: being inside it means hydrate is thermodynamically favored, not that hydrate was detected.
      </Alert>
      <MonitorBar data={data} params={params} onOnly={(v) => updateParams({ only: v })} here="/pt-trajectory" />
      <Text size="xs" c="dimmed" data-testid="pt-data-info" data-count={series.length}
        data-revisions={[...new Set(series.map((r) => r.rev ?? 'none'))].sort().join(',')}
        data-first-ms={series.length ? series[0].wall : ''} data-last-ms={series.length ? series[series.length - 1].wall : ''}
        data-first-source-ts={isCsv ? (windowSamples[0]?.source_timestamp_utc ?? '') : review && basis === 'timestamp' && series[0]?.obsMs ? new Date(series[0].obsMs).toISOString() : ''}
        data-last-source-ts={isCsv ? (windowSamples[windowSamples.length - 1]?.source_timestamp_utc ?? '') : review && basis === 'timestamp' && series.at(-1)?.obsMs ? new Date(series.at(-1)!.obsMs!).toISOString() : ''}
        data-review={String(review)}>
        {review ? `Showing ${series.length} samples of the saved record${run ? ` of run ${run.run_id}` : ''}` : windowed && run?.started_utc ? `Showing ${series.length} samples of run ${run.run_id}'s window` : `Showing ${series.length} samples (all data)`}
      </Text>
      {run && !review && run.source.mismatch && run.status !== 'ended' && (
        <Alert color="orange" variant="light" title="Source differs from this run's bound revision" data-testid="pt-run-mismatch">
          Run {run.run_id} is bound to source revision {run.source.bound_revision}, but revision {run.source.active_revision ?? 'none'} is active.
          The data below comes from the active source and is not attributed to the run.
        </Alert>
      )}
      {source.status === 'no-source' && !review && (
        <Alert color="blue" variant="light" title="No source is active" data-testid="pt-no-source">
          Measured values come from the active configuration. <Link to="/setup">Open Instrument Setup</Link> to choose a source.
        </Alert>
      )}
      {(review || source.active) && !eqOk && data.state !== 'loading' && (
        <Alert color="yellow" variant="light" title={source.mode === 'LAB_CONTROLLER' && !review ? 'Pressure-dependent calculations unavailable' : 'Equilibrium hidden'} data-testid="pt-no-eq">
          {eqReason}
        </Alert>
      )}

      {stages.rec && (
        <PtStagePath rec={stages.rec} evidenceHref={(e) => (e.path && data.key ? portalApi.evidenceUrl(data.key, e.path) : null)}
          onMark={canWrite ? async (i, t) => { const r = await runApi.stageMark(stages.rec!.run_id, i, t); if (r.ok) stages.reload(); return r.ok ? null : r.error.error; } : undefined} />
      )}
      {stages.rec ? (
        <Accordion variant="contained"><Accordion.Item value="rehearsal">
          <Accordion.Control>Rehearsal plan and manual setpoint tracking (separate from this run&apos;s stages)</Accordion.Control>
          <Accordion.Panel><Stack gap="md">{rehearsal}</Stack></Accordion.Panel>
        </Accordion.Item></Accordion>
      ) : rehearsal}
    </Stack>
  );
}
