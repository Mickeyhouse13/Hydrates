/** Protocols & Run Control (Step 2).
 *
 * Connects the existing protocol templates, run lifecycle and experiment records to the saved Instrument Setup source,
 * so one run id follows the data from creation through monitoring to review. Simulation and imported-data review only:
 * nothing on this page can command an instrument. "Pause" pauses the run WORKFLOW; the connection, the sample stream
 * and any recording are separate (see the status strip).
 */
import { useAuth } from '../hooks/auth';
import { CapillaryPicker } from '../components/CapillaryPicker';
import { GaugeCard } from '../components/run/GaugeCard';
import { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Accordion, Alert, Anchor, Badge, Button, Card, Checkbox, Grid, Group, Loader, NumberInput, Progress, Select, SimpleGrid, Stack,
  Switch, Table, Text, TextInput, Textarea, Title,
} from '@mantine/core';
import {
  IconAlertTriangle, IconCheck, IconCircle, IconExternalLink, IconPlayerPause, IconPlayerPlay, IconPlayerStop, IconPlus,
} from '@tabler/icons-react';
import { protocolApi } from '../utils/api';
import { runApi, type RunResult } from '../utils/runControlApi';
import type { RunContext } from '../hooks/useRunContext';
import type { SourceData } from '../hooks/useSourceData';
import type { LabRun, RunEvent } from '../types/runControl';
import type { PtSettings, StageChannel, StageCheck } from '../types/ptStages';
import type { EvidenceKey, GasInfo, Mode, ProtocolTemplateMeta, StepRecordDTO, TelemetryFrame } from '../types';
import { ProtocolExplorer } from './ProtocolExplorer';
import { ChannelReadiness } from '../components/run/ChannelReadiness';
import { RunStudyCard, StudyPlanCard, type StudyChoice } from '../components/run/StudyPlanCard';
import { RunReadinessCard } from '../components/run/RunReadinessCard';

interface Props {
  ctx: RunContext;
  source: SourceData;
  mode: Mode;
  frames: TelemetryFrame[];
}

/** A protocol parameter as a reader would write it: 'pressure_bar' 26.5 -> 'Pressure 26.5 bar'. */
const UNIT_SUFFIX: [string, string][] = [['_k_per_min', 'K/min'], ['_bar', 'bar'], ['_k', 'K'], ['_c', '°C'], ['_min', 'min'], ['_s', 's'], ['_mm', 'mm'], ['_um', 'µm'], ['_ul_min', 'µL/min'], ['_sccm', 'sccm']];
function paramText(k: string, v: unknown): string {
  if (k === 'bench') return v ? 'Unpressurized bench test' : 'Pressurized';
  const hit = [...UNIT_SUFFIX].sort((a, b) => b[0].length - a[0].length).find(([suf]) => k.endsWith(suf));
  const name = (hit ? k.slice(0, -hit[0].length) : k).replace(/_/g, ' ');
  return `${name.charAt(0).toUpperCase()}${name.slice(1)} ${String(v)}${hit ? ` ${hit[1]}` : ''}`;
}

const STATUS_COLOR: Record<string, string> = { not_started: 'gray', running: 'green', paused: 'orange', ended: 'blue', interrupted: 'red' };
const EVIDENCE_LABEL: Record<string, string> = {
  microscope_observation: 'Microscope observation', raman_confirmation: 'Raman confirmation', video_analysis: 'Video / front-tracking analysis',
  temperature_stable: 'Temperature stable at target', pressure_stable: 'Pressure stable at target',
  equilibrium_replicate: 'Equilibrium replicate recorded', operator_confirmation: 'Operator confirmation',
};
/** Mirrors the server's run_control._mode_allowed: SIMULATION, or LIVE with readings coming from the desktop
 *  Lab Controller's feeds (a LAB_CONTROLLER source can only be saved while the app is bridged). Read-only either way. */
function runActionsAllowed(mode: Mode, source: SourceData): boolean {
  return mode === 'SIMULATION' || (mode === 'LIVE' && source.active?.mode === 'LAB_CONTROLLER');
}
const newId = () => (typeof crypto !== 'undefined' && 'randomUUID' in crypto ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(16).slice(2)}`);

function fmtElapsed(s: number | null): string {
  if (s === null || !Number.isFinite(s)) return '—';
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = Math.floor(s % 60);
  return `${h ? `${h}:` : ''}${String(m).padStart(h ? 2 : 1, '0')}:${String(sec).padStart(2, '0')}`;
}
const fmtTs = (iso: string) => iso.replace('T', ' ').replace(/\.\d+/, '').replace(/(\+00:00|Z)$/, ' UTC');

function eventText(e: RunEvent): string {
  const d = e.detail as Record<string, unknown>;
  switch (e.kind) {
    case 'created': return `Run created (protocol ${d.template}, source revision ${d.source_revision}, ${d.source_mode})`;
    case 'checklist': return `${d.confirmed ? 'Confirmed' : 'Unconfirmed'}: ${d.label}`;
    case 'started': return d.review_session ? 'Review session started (imported data)' : d.source_mode === 'LAB_CONTROLLER' ? 'Run started (Lab Controller)' : 'Run started (simulation)';
    case 'paused': return 'Run workflow paused (connection and samples unaffected)';
    case 'resumed': return 'Run workflow resumed';
    case 'step_confirmed': return `Step ${(e.step_index ?? 0) + 1} confirmed: ${d.title}${d.notes ? ` — ${d.notes}` : ''}`;
    case 'step_skipped': return `Step ${(e.step_index ?? 0) + 1} skipped: ${d.reason}`;
    case 'stage_criteria_met': return `Step ${(e.step_index ?? 0) + 1}: readings met the stage criteria`;
    case 'stage_criteria_lost': return `Step ${(e.step_index ?? 0) + 1}: readings no longer meet the stage criteria${Array.isArray(d.reasons) ? ` (${d.reasons.join(' ')})` : ''}`;
    case 'stage_mark': return `Step ${(e.step_index ?? 0) + 1} marked on the imported record at ${(Number(d.t_s) / 60).toFixed(1)} min: ${d.title}`;
    case 'step_changed': return `Moved to step ${Number(d.to) + 1}`;
    case 'gauge_reading': return `${d.value} ${d.unit} = ${Number(d.bar_abs).toFixed(2)} ± ${Number(d.uncertainty_bar).toFixed(2)} bar abs, gauge ${(d.gauge as { id?: string } | undefined)?.id ?? ''}, read by eye${d.read_by ? ` (${d.read_by})` : ''}`;
    case 'gauge_reading_withdrawn': return `Gauge reading withdrawn: ${d.reason}`;
    case 'note': return `Note: ${d.note}`;
    case 'finished': return `Run finished${d.review_summary ? ` (reviewed ${(d.review_summary as { n_samples: number }).n_samples} imported samples)` : ''}${d.final_notes ? ` — ${d.final_notes}` : ''}`;
    case 'interrupted': return `Interrupted: ${d.reason}`;
    default: return e.kind;
  }
}

export function RunControl({ ctx, source, mode, frames }: Props) {
  const { run } = ctx;
  return (
    <Stack gap="md">
      <Group justify="space-between" align="flex-start">
        <div>
          <Title order={2}>Protocols &amp; Run Control</Title>
          <Text size="sm" c="dimmed">
            Create a run from a protocol and the saved source, then follow it from start to the Experimental Portal.
            Simulation, Lab Controller recording and imported-data review; this page never commands an instrument.
          </Text>
        </div>
      </Group>

      {ctx.error && <Alert color="red" variant="light" icon={<IconAlertTriangle size={16} />} title="Run context unavailable">{ctx.error}</Alert>}
      {!runActionsAllowed(mode, source) && (
        <Alert color="red" variant="filled" icon={<IconAlertTriangle size={16} />} title={`Application is in ${mode} mode`} data-testid="mode-blocked">
          Run actions are available only in SIMULATION mode, or in LIVE mode with the Lab Controller as the saved source,
          and are refused by the server otherwise. No instrument is commanded from this page.
        </Alert>
      )}

      {ctx.loading && !run ? (
        <Group gap="xs"><Loader size="xs" /><Text size="sm">Loading the saved run…</Text></Group>
      ) : (
        <RunBody ctx={ctx} source={source} mode={mode} />
      )}

      <Accordion variant="contained" chevronPosition="left">
        <Accordion.Item value="legacy">
          <Accordion.Control>Direct protocol explorer (evidence tools for existing protocol runs)</Accordion.Control>
          <Accordion.Panel><ProtocolExplorer frames={frames} mode={mode}
            creationDisabledReason="New runs are created with “Create run” above, so every run is bound to the saved source revision. This explorer no longer creates unbound runs." /></Accordion.Panel>
        </Accordion.Item>
      </Accordion>
    </Stack>
  );
}

function RunBody({ ctx, source, mode }: { ctx: RunContext; source: SourceData; mode: Mode }) {
  const { run } = ctx;
  const [creating, setCreating] = useState(false);
  const [setupTemplate, setSetupTemplate] = useState('B');                 // the template picked in the setup form
  const [study, setStudy] = useState<StudyChoice | null>(null);            // the study and group a new run joins
  const showSetup = !run || creating;
  return (
    <Stack gap="md">
      {run && !creating && <RunHeader run={run} fetchedAtMs={ctx.fetchedAtMs} onNew={() => setCreating(true)} />}
      {showSetup ? <StudyPlanCard value={study} onChange={setStudy} /> : run && <RunStudyCard study={run.meta.study} />}
      <Grid gap="md">
        <Grid.Col span={{ base: 12, lg: 7 }}>
          <Stack gap="md">
            {showSetup
              ? <SetupCard ctx={ctx} source={source} mode={mode} study={study} onCreated={() => setCreating(false)} onCancel={run ? () => setCreating(false) : undefined} onTemplate={setSetupTemplate} />
              : run && <RunSummaryCard run={run} />}
            <StepsCard ctx={ctx} showSetup={showSetup} />
          </Stack>
        </Grid.Col>
        <Grid.Col span={{ base: 12, lg: 5 }}>
          <Stack gap="md">
            <ReadinessCard run={showSetup ? null : run} source={source} setupTemplate={setupTemplate} />
            {run && !showSetup && <RunReadinessCard run={run} />}
            {run && !showSetup && <ChecklistAndControls ctx={ctx} run={run} />}
            {run && !showSetup && <GaugeCard key={run.run_id} ctx={ctx} run={run} />}
            {run && !showSetup && <CurrentStepCard ctx={ctx} run={run} />}
          </Stack>
        </Grid.Col>
      </Grid>
      {run && !showSetup && <RunLog run={run} />}
    </Stack>
  );
}

// ---------------------------------------------------------------------------

function RunHeader({ run, fetchedAtMs, onNew }: { run: LabRun; fetchedAtMs: number; onNew: () => void }) {
  const { canWrite, readOnlyHint } = useAuth();
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => { const id = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(id); }, []);
  const elapsed = run.elapsed_s === null ? null : run.elapsed_s + (run.status === 'running' ? Math.max(0, now - fetchedAtMs) / 1000 : 0);
  const idx = run.current_index ?? 0;
  const step = run.protocol?.steps[idx];
  return (
    <Card withBorder data-testid="run-header">
      <Group justify="space-between" wrap="wrap" gap="md">
        <Group gap="md" wrap="wrap">
          <div>
            <Text size="xs" c="dimmed">Run ID</Text>
            <Text fw={700} data-testid="run-id">{run.run_id}</Text>
          </div>
          {run.serial && (
            <div>
              <Text size="xs" c="dimmed">Serial number</Text>
              <Text fw={700} ff="monospace" data-testid="run-serial">{run.serial}</Text>
            </div>
          )}
          <div>
            <Text size="xs" c="dimmed">Status</Text>
            <Badge color={STATUS_COLOR[run.status]} data-testid="run-status">{run.status.replace('_', ' ')}</Badge>
          </div>
          <div>
            <Text size="xs" c="dimmed">Run elapsed</Text>
            <Text fw={600} data-testid="run-elapsed">{fmtElapsed(elapsed)}</Text>
          </div>
          <div>
            <Text size="xs" c="dimmed">Current step</Text>
            <Text fw={600} data-testid="run-step">{step ? `${idx + 1} of ${run.protocol?.steps.length}: ${step.title}` : '—'}</Text>
          </div>
          <div>
            <Text size="xs" c="dimmed">Source</Text>
            <Badge color={run.source.mode === 'SIMULATION' ? 'yellow' : run.source.mode === 'LAB_CONTROLLER' ? 'green' : 'blue'} variant="light" data-testid="run-source-label">
              {run.source.label} · revision {run.source.bound_revision}
            </Badge>
          </div>
        </Group>
        <Button variant="light" leftSection={<IconPlus size={16} />} onClick={onNew} disabled={!canWrite} title={canWrite ? undefined : readOnlyHint}>New run</Button>
      </Group>
      <Text size="xs" c="dimmed" mt="xs">{run.scope.note}</Text>
    </Card>
  );
}

function RunSummaryCard({ run }: { run: LabRun }) {
  const cap = run.meta.capillary;
  return (
    <Card withBorder aria-labelledby="h-summary">
      <Title order={4} id="h-summary" mb="xs">Run setup</Title>
      <Table withRowBorders={false} verticalSpacing={2} fz="sm">
        <Table.Tbody>
          <Table.Tr><Table.Td c="dimmed" w={170}>Name</Table.Td><Table.Td data-testid="run-name">{run.name}</Table.Td></Table.Tr>
          <Table.Tr><Table.Td c="dimmed">Study / group</Table.Td><Table.Td data-testid="run-study-row">{run.meta.study ? `${run.meta.study.id} / ${run.meta.study.group}` : 'none (exploratory)'}</Table.Td></Table.Tr>
          <Table.Tr><Table.Td c="dimmed">Protocol</Table.Td><Table.Td>{run.template.id} — {run.template.name} (v{run.template.version})</Table.Td></Table.Tr>
          <Table.Tr><Table.Td c="dimmed">Gas / liquid</Table.Td><Table.Td>{run.meta.gas || '—'} / {run.meta.liquid || '—'}</Table.Td></Table.Tr>
          <Table.Tr><Table.Td c="dimmed">Capillary / stage</Table.Td><Table.Td>{cap?.kind ? `${cap.kind}: ` : ''}{cap?.label || '—'}</Table.Td></Table.Tr>
          {run.meta.stage_revision && <Table.Tr><Table.Td c="dimmed">Stage revision</Table.Td><Table.Td data-testid="run-stage-revision">{run.meta.stage_revision.id} — {run.meta.stage_revision.label}</Table.Td></Table.Tr>}
          <Table.Tr><Table.Td c="dimmed">Conditions</Table.Td><Table.Td>{Object.entries(run.template_params).map(([k, v]) => paramText(k, v)).join(' · ') || 'template defaults'}</Table.Td></Table.Tr>
          <Table.Tr><Table.Td c="dimmed">Experiment record</Table.Td><Table.Td data-testid="run-experiment-id">{run.experiment_id ?? '—'}</Table.Td></Table.Tr>
        </Table.Tbody>
      </Table>
    </Card>
  );
}

function SourceSummary({ source }: { source: SourceData }) {
  const a = source.active;
  if (!a) {
    return (
      <Alert color="yellow" variant="light" icon={<IconAlertTriangle size={16} />} title="No saved source" data-testid="no-source-alert">
        A run needs a saved source. <Anchor component={Link} to="/setup">Open Instrument Setup</Anchor> to choose and save one.
      </Alert>
    );
  }
  const cal = Object.entries(a.config.calibration ?? {});
  return (
    <Stack gap={2} data-testid="setup-source">
      <Group gap="xs">
        <Badge color={a.mode === 'SIMULATION' ? 'yellow' : a.mode === 'LAB_CONTROLLER' ? 'green' : 'blue'}>{a.mode === 'SIMULATION' ? 'SIMULATION' : a.mode === 'LAB_CONTROLLER' ? 'LAB CONTROLLER' : 'IMPORTED DATA'}</Badge>
        <Text size="sm" fw={600}>Revision {a.revision}</Text>
        {a.config.source.filename && <Text size="sm">{a.config.source.filename}</Text>}
      </Group>
      <Text size="xs" c="dimmed">
        {a.mode === 'SIMULATION' ? 'Generated signals, no hardware.' : a.mode === 'LAB_CONTROLLER' ? 'Records the instrument readbacks from the desktop controller.' : 'A review session replays the file as saved, with its original sample timestamps.'}
        {' '}Pressure basis: {a.config.pressure_basis}.
      </Text>
      <Text size="xs" c="dimmed">
        Calibration references:{' '}
        {cal.length ? cal.map(([k, v]) => `${k.replace('_', ' ')}: ${v.reference || 'none recorded'} (${(v.status ?? 'unknown').replace('_', ' ')})`).join('; ') : 'none recorded'}
      </Text>
    </Stack>
  );
}

function SetupCard({ ctx, source, mode, study, onCreated, onCancel, onTemplate }: { ctx: RunContext; source: SourceData; mode: Mode; study: StudyChoice | null; onCreated: () => void; onCancel?: () => void; onTemplate?: (id: string) => void }) {
  const { canWrite } = useAuth();
  const [templates, setTemplates] = useState<ProtocolTemplateMeta[]>([]);
  const [templateId, setTemplateId] = useState<string>('B');
  const [gas, setGas] = useState<'CO2' | 'CH4'>('CO2');
  const [gasInfo, setGasInfo] = useState<GasInfo[]>([]);
  const [pressure, setPressure] = useState<number>(26.5);
  const [preview, setPreview] = useState<{ text: string; ok: boolean } | null>(null);
  const [waterLength, setWaterLength] = useState<number | ''>('');
  const [subcooling, setSubcooling] = useState<number>(3);
  const [cycle, setCycle] = useState<CycleInputs>(CYCLE_DEFAULTS);          // protocol E only
  const [name, setName] = useState('');
  const [liquid, setLiquid] = useState('');
  const [capKind, setCapKind] = useState<string>('capillary');
  const [capLabel, setCapLabel] = useState('');
  const [capId, setCapId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const keyRef = useRef<string>(newId());
  const [stageRev, setStageRev] = useState<{ id: string; label: string; n_files: number } | null>(null);
  useEffect(() => {
    if (capKind !== 'stage') return;
    let alive = true;
    void fetch(`${import.meta.env.VITE_API_URL || ''}/api/stage/revision`).then((r) => r.json()).then((j) => { if (alive) setStageRev(j); }).catch(() => { if (alive) setStageRev(null); });
    return () => { alive = false; };
  }, [capKind]);

  useEffect(() => {
    let alive = true;
    protocolApi.listTemplates(gas).then((r) => { if (alive) setTemplates(r.templates as ProtocolTemplateMeta[]); }).catch(() => { if (alive) setErr('Could not load the protocol templates'); });
    return () => { alive = false; };
  }, [gas]);
  useEffect(() => { protocolApi.gases().then((r) => setGasInfo(r.gases ?? [])).catch(() => setGasInfo([])); }, []);
  const tpl = templates.find((t) => t.id === templateId);
  const gi = gasInfo.find((g) => g.gas === gas);
  const [pMin, pMax] = gi?.p_range_bar ?? (gas === 'CO2' ? [15, 44.5] : [1, 150]);
  const pressureOk = pressure >= pMin && pressure <= pMax;
  const gasLabel = gas === 'CO2' ? 'CO₂' : 'CH₄';
  // the template's own target at this gas and pressure, so the operator sees the T_eq the run will use
  useEffect(() => {
    if (!pressureOk || (tpl && tpl.available === false)) return;
    let alive = true;
    const q: Record<string, string | number | boolean> = { gas, pressure_bar: pressure, ...(templateId === 'E' ? cycleParams(cycle) : {}) };
    if (templateId !== 'C') q.subcooling_k = subcooling;
    protocolApi.previewTemplate(templateId, q).then((r) => {
      if (!alive) return;
      const st = (r as { settings?: PtSettings }).settings;
      if (st) {
        setPreview({ ok: true, text: `Start ${st.start_c.toFixed(2)} °C, cool for ${st.cooling_min.toFixed(1)} min, hold at ${st.hold_c.toFixed(2)} °C${st.bench ? ', unpressurized' : ` and ${st.pressure_bar} bar abs`} · T_eq ${st.t_eq_c.toFixed(2)} °C at ${st.design_pressure_bar} bar abs from ${st.t_eq_source}` });
        return;
      }
      const steps = (r as { steps?: { target?: { t_c: number | null; label: string; t_eq_source: string } | null }[] }).steps ?? [];
      const t = steps.map((s) => s.target).find((x) => x && x.t_c !== null && x.t_eq_source);
      setPreview(t ? { ok: true, text: `${t.label}: ${t.t_c!.toFixed(2)} °C at ${pressure} bar abs · T_eq from ${t.t_eq_source}` } : null);
    }).catch(() => { if (alive) setPreview({ ok: false, text: templateId === 'E' ? 'These settings are outside the protocol’s limits, or the start is not warm enough to lie outside the hydrate region' : 'Could not compute the template targets at this pressure' }); });
    return () => { alive = false; };
  }, [gas, pressure, subcooling, templateId, pressureOk, tpl, cycle]);
  const chooseGas = (g: 'CO2' | 'CH4') => {
    setGas(g);
    setPreview(null);
    const info = gasInfo.find((x) => x.gas === g);
    setPressure(info?.default_pressure_bar ?? (g === 'CO2' ? 26.5 : 50));
    if (g === 'CO2' && templateId === 'A') { setTemplateId('B'); onTemplate?.('B'); }
  };

  const missing: string[] = [];
  if (!source.active) missing.push('a saved source');
  if (!name.trim()) missing.push('a run name');
  if (!runActionsAllowed(mode, source)) missing.push('SIMULATION mode, or the Lab Controller as the saved source in LIVE mode');
  if (capKind === 'stage' && !stageRev) missing.push('the stage revision (could not be read)');
  if (!pressureOk) missing.push(`a pressure within ${pMin}–${pMax} bar abs for ${gasLabel}`);
  if (tpl && tpl.available === false) missing.push(`a template that applies to ${gasLabel}`);
  if (study && !study.group) missing.push('a study group');
  const create = async () => {
    setBusy(true); setErr(null);
    const params: Record<string, number | boolean> = { pressure_bar: pressure, ...(templateId === 'E' ? cycleParams(cycle) : {}) };
    if (templateId !== 'C') params.subcooling_k = subcooling;
    const r: RunResult = await runApi.create({
      template_id: templateId, params, name: name.trim(), gas, liquid, ...(waterLength !== '' ? { water_length_mm: waterLength } : {}), capillary: capKind === 'capillary' && capId ? { kind: capKind, registry_id: capId } : { kind: capKind, label: capLabel }, idempotency_key: keyRef.current,
      ...(capKind === 'stage' && stageRev ? { stage_revision: stageRev.id } : {}),
      ...(study?.group ? { study: { id: study.id, group: study.group } } : {}),
    });
    setBusy(false);
    if (r.ok) { keyRef.current = newId(); ctx.adopt(r.run); onCreated(); }
    else setErr(r.error.code === 'source_missing'
      ? 'No saved source is active. Open Instrument Setup and save one.' : `${r.error.error} (${r.error.code})`);
  };

  return (
    <Card withBorder aria-labelledby="h-setup">
      <Title order={4} id="h-setup" mb="xs">New run</Title>
      <Stack gap="sm">
        <Select label="Guest gas" data={[{ value: 'CO2', label: 'CO₂ (carbon dioxide)' }, { value: 'CH4', label: 'CH₄ (methane)' }]}
          value={gas} onChange={(v) => v && chooseGas(v as 'CO2' | 'CH4')} allowDeselect={false} data-testid="gas-select" />
        <Select label="Protocol template" data={templates.map((t) => ({
          value: t.id, label: t.available === false ? `${t.id} — not for ${gasLabel}` : `${t.id} — ${t.name}`, disabled: t.available === false,
        }))}
          value={templateId} onChange={(v) => { if (v) { setTemplateId(v); onTemplate?.(v); } }} allowDeselect={false} />
        {tpl && tpl.available === false && <Alert color="yellow" variant="light" p="xs"><Text size="xs">{tpl.reason}</Text></Alert>}
        {tpl && tpl.available !== false && (
          <Alert color={tpl.historical_reference ? 'yellow' : 'blue'} variant="light" p="xs">
            <Text size="xs">{tpl.summary}</Text>
            {tpl.historical_reference && <Text size="xs" fw={600}>Historical reference only: not an approved MH-100 operating procedure.</Text>}
          </Alert>
        )}
        <Group grow align="flex-start">
          <NumberInput label="Pressure (bar abs)" value={pressure} onChange={(v) => setPressure(Number(v) || 0)} min={pMin} max={pMax} step={0.5}
            error={pressureOk ? undefined : `${gasLabel}: ${pMin}–${pMax} bar abs`} data-testid="pressure-input"
            description={gas === 'CO2' ? '370 psig = 26.5 bar abs' : undefined} />
          {templateId !== 'C' && <NumberInput label="Target subcooling (K)" value={subcooling} onChange={(v) => setSubcooling(Number(v) || 0)} min={1} max={6} step={1} />}
        </Group>
        {templateId === 'E' && <CycleSettings v={cycle} onChange={setCycle} />}
        {pressureOk && preview && (
          <Text size="xs" c={preview.ok ? undefined : 'red'} data-testid="teq-preview">
            {preview.text}{gas === 'CO2' && preview.ok ? ' (model only, not yet checked against CO₂ measurements)' : ''}
          </Text>
        )}
        <TextInput label="Run name" required value={name} onChange={(e) => setName(e.currentTarget.value)} placeholder="e.g. CH4 hydrate formation, capillary 1" />
        <Group grow>
          <TextInput label="Liquid" value={liquid} onChange={(e) => setLiquid(e.currentTarget.value)} placeholder="deionized water" />
        </Group>
        <Group grow align="flex-end">
          <Select label="Configuration" data={[{ value: 'capillary', label: 'Capillary' }, { value: 'stage', label: 'Stage' }]}
            value={capKind} onChange={(v) => v && setCapKind(v)} allowDeselect={false} />
          {capKind === 'stage' && <TextInput label="Stage ID" value={capLabel} onChange={(e) => setCapLabel(e.currentTarget.value)} placeholder="e.g. stage-A" />}
        </Group>
        {capKind === 'capillary' && <CapillaryPicker value={capId} onChange={setCapId} label={capLabel} onLabel={setCapLabel} />}
        {capKind === 'capillary' && (
          <NumberInput label="Water-filled length (mm, optional)" value={waterLength} min={0.1} max={5000} step={1} data-testid="water-length"
            onChange={(v) => setWaterLength(v === '' ? '' : Number(v))}
            description="With the capillary's inner diameter this gives the water volume and wetted wall area, so nucleation rates can be compared per volume and per area." />
        )}
        {capKind === 'stage' && stageRev && (
          <Text size="xs" data-testid="stage-revision-note">Stage revision recorded with this run: <b>{stageRev.id}</b> — {stageRev.label}, {stageRev.n_files} files (planning only; identifies the file set, does not certify the physical stage).</Text>
        )}
        <div>
          <Text size="sm" fw={500} mb={4}>Saved source (from Instrument Setup)</Text>
          <SourceSummary source={source} />
        </div>
        {err && <Alert color="red" variant="light" icon={<IconAlertTriangle size={16} />} data-testid="create-error">{err}</Alert>}
        <Group justify="space-between">
          <Text size="xs" c="dimmed">{missing.length ? `To create: ${missing.join(', ')}.` : `The run is bound to the saved source revision shown above${study?.group ? ` and joins study ${study.id}, group ${study.group}` : ' (exploratory: no study)'}.`}</Text>
          <Group gap="xs">
            {onCancel && <Button variant="default" onClick={onCancel}>Cancel</Button>}
            <Button onClick={create} loading={busy} disabled={missing.length > 0 || !canWrite} data-testid="create-run">Create run</Button>
          </Group>
        </Group>
      </Stack>
    </Card>
  );
}

interface CycleInputs { start_c: number | ''; cooling_k_per_min: number; hold_min: number; t_tol_k: number; p_tol_bar: number; window_s: number; bench: boolean }
const CYCLE_DEFAULTS: CycleInputs = { start_c: '', cooling_k_per_min: 0.5, hold_min: 60, t_tol_k: 0.2, p_tol_bar: 0.5, window_s: 300, bench: false };
/** The protocol's parameters: a blank start temperature is left out, so the server uses T_eq + 5 K. */
function cycleParams({ start_c, ...rest }: CycleInputs): Record<string, number | boolean> {
  return start_c === '' ? rest : { start_c, ...rest };
}

function CycleSettings({ v, onChange }: { v: CycleInputs; onChange: (v: CycleInputs) => void }) {
  const num = (k: 'cooling_k_per_min' | 'hold_min' | 't_tol_k' | 'p_tol_bar' | 'window_s', label: string, min: number, max: number, step: number) => (
    <NumberInput size="xs" label={label} value={v[k]} min={min} max={max} step={step} onChange={(x) => onChange({ ...v, [k]: Number(x) || 0 })} data-testid={`cycle-${k}`} />
  );
  return (
    <Stack gap="xs" data-testid="cycle-settings">
      <SimpleGrid cols={{ base: 2, sm: 3 }}>
        <NumberInput size="xs" label="Start temperature (°C)" placeholder="T_eq + 5 K" value={v.start_c} max={40} step={0.5} onChange={(x) => onChange({ ...v, start_c: x === '' ? '' : Number(x) })} data-testid="cycle-start_c" />
        {num('cooling_k_per_min', 'Cooling rate (K/min)', 0.05, 10, 0.1)}
        {num('hold_min', 'Hold (min)', 0.5, 4320, 10)}
        {num('t_tol_k', 'Temperature tolerance (± K)', 0.02, 5, 0.1)}
        {!v.bench && num('p_tol_bar', 'Pressure tolerance (± bar)', 0.05, 20, 0.1)}
        {num('window_s', 'Stable for (s)', 10, 3600, 30)}
      </SimpleGrid>
      <Switch size="sm" label="Unpressurized bench test (checks temperature only)" checked={v.bench} onChange={(e) => onChange({ ...v, bench: e.currentTarget.checked })} data-testid="cycle-bench" />
      <Text size="xs" c="dimmed">Starting values for planning, not approved limits. Agree them with your supervisor before a pressurized run.</Text>
    </Stack>
  );
}

function StageChannelRow({ name, unit, c }: { name: string; unit: string; c: StageChannel }) {
  return (
    <Group justify="space-between" wrap="nowrap" data-testid={`stage-${name.toLowerCase().replace(/ /g, '-')}`} data-state={c.state}>
      <Text size="sm">{name}: <b>{c.value === null ? '—' : `${c.value.toFixed(2)} ${unit}`}</b>
        <Text span size="xs" c="dimmed"> target {c.target.toFixed(2)} ± {c.tolerance} {unit}{c.from_plan != null && c.planned_now !== c.target ? `, ${c.from_plan >= 0 ? '+' : ''}${c.from_plan.toFixed(2)} from the plan now` : ''}</Text></Text>
      <Badge size="sm" variant="light" color={c.state !== 'ok' ? 'red' : c.within ? 'green' : 'orange'}>{c.state !== 'ok' ? `${c.state}${c.age_s !== null ? ` (${Math.round(c.age_s)} s old)` : ''}` : c.within ? 'within tolerance' : 'outside tolerance'}</Badge>
    </Group>
  );
}

/** What the readings say about the stage in progress. The server refuses a confirmation these readings do not support. */
function StageCheckPanel({ c }: { c: StageCheck }) {
  return (
    <Stack gap={4} mt="xs" data-testid="stage-check" data-met={String(c.met)}>
      <StageChannelRow name="Temperature" unit="°C" c={c.temperature} />
      {c.pressure ? <StageChannelRow name="Reactor pressure" unit="bar" c={c.pressure} /> : c.bench && <Text size="xs" c="dimmed">Unpressurized bench test: pressure is not checked.</Text>}
      {c.need_s !== null && (
        <div>
          <Progress value={Math.min(100, (c.in_stage_s / c.need_s) * 100)} color={c.met ? 'green' : 'blue'} aria-label="Time in this stage" />
          <Text size="xs" c="dimmed">{fmtElapsed(c.in_stage_s)} in this stage; at least {fmtElapsed(c.need_s)} needed</Text>
        </div>
      )}
      {c.met ? <Text size="sm" c="green" fw={600}>The readings meet this stage&apos;s criteria. You decide when to move on.</Text>
        : <Text size="sm" data-testid="stage-reasons">{c.reasons.join(' ')}</Text>}
    </Stack>
  );
}

function StepsCard({ ctx, showSetup }: { ctx: RunContext; showSetup: boolean }) {
  const run = showSetup ? null : ctx.run;
  const steps = run?.protocol?.steps;
  return (
    <Card withBorder aria-labelledby="h-steps">
      <Group justify="space-between" mb="xs">
        <Title order={4} id="h-steps">Protocol steps</Title>
        {run?.protocol && <Text size="xs" c="dimmed">{run.protocol.progress.completed} of {run.protocol.progress.total} done</Text>}
      </Group>
      {run && steps ? (
        <Stack gap={6} data-testid="step-list">
          <Progress value={(run.protocol!.progress.completed / Math.max(1, run.protocol!.progress.total)) * 100} />
          {steps.map((s, i) => (
            <Group key={s.id} gap="xs" wrap="nowrap" align="flex-start">
              <Badge size="sm" color={s.status === 'completed' ? 'green' : s.status === 'skipped' ? 'gray' : s.status === 'active' ? 'blue' : 'gray'}
                variant={i === run.current_index ? 'filled' : 'light'} w={84}>{s.status}</Badge>
              <Text size="sm" fw={i === run.current_index ? 700 : 400}>{i + 1}. {s.title}</Text>
            </Group>
          ))}
        </Stack>
      ) : (
        <Text size="sm" c="dimmed" data-testid="steps-empty">The steps of the selected template are saved with the run when it is created.</Text>
      )}
    </Card>
  );
}

function ReadinessCard({ run, source, setupTemplate }: { run: LabRun | null; source: SourceData; setupTemplate: string }) {
  // Channel readiness before recording: while setting a run up, or for a run created but not started yet.
  const before = !run ? { template: setupTemplate, mode: source.active?.mode ?? null } : run.status === 'not_started' ? { template: run.template.id, mode: run.source.mode } : null;
  return (
    <Card withBorder aria-labelledby="h-ready">
      <Title order={4} id="h-ready" mb="xs">Source readiness</Title>
      {before?.mode === 'LAB_CONTROLLER' && (
        <div style={{ marginBottom: 8 }}><ChannelReadiness templateId={before.template} sourceMode={before.mode} /></div>
      )}
      {!run ? (
        source.active ? (
          <Group gap="xs" data-testid="readiness-ok">
            <IconCheck size={16} color="var(--mantine-color-green-7)" aria-label="ok" />
            <Text size="sm">Saved source revision {source.active.revision} ({source.active.mode === 'SIMULATION' ? 'simulation' : source.active.mode === 'LAB_CONTROLLER' ? 'Lab Controller' : 'imported data'}) is ready to bind.</Text>
          </Group>
        ) : (
          <Group gap="xs" data-testid="readiness-missing">
            <IconAlertTriangle size={16} color="var(--mantine-color-red-7)" aria-label="not ready" />
            <Text size="sm">Not ready: no saved source is active.</Text>
          </Group>
        )
      ) : (
        <Stack gap="xs" data-testid="readiness">
          <Group gap="xs">
            <Badge color={run.source.mode === 'SIMULATION' ? 'yellow' : run.source.mode === 'LAB_CONTROLLER' ? 'green' : 'blue'}>{run.source.label}</Badge>
            <Text size="sm">Bound to revision <b>{run.source.bound_revision}</b>{run.source.filename ? ` · ${run.source.filename}` : ''}</Text>
          </Group>
          <Text size="xs" c="dimmed">
            Pressure basis: {run.source.pressure_basis ?? 'unknown'}. Calibration:{' '}
            {Object.entries(run.source.calibration).map(([k, v]) => `${k.replace('_', ' ')}: ${v.reference || 'none recorded'} (${(v.status ?? 'unknown').replace('_', ' ')})`).join('; ') || 'none recorded'}.
          </Text>
          {run.source.mismatch && run.status !== 'ended' && (
            <Alert color="orange" variant="light" icon={<IconAlertTriangle size={16} />} title="Active source differs from this run" data-testid="source-mismatch">
              Instrument Setup now has revision {run.source.active_revision ?? 'none'} active. Samples of that revision are not attributed to this run.{' '}
              <Anchor component={Link} to="/setup">Open Instrument Setup</Anchor>
            </Alert>
          )}
          {run.recording.active && <Text size="xs" c="dimmed">Recording samples of revision {run.source.bound_revision} to the experiment record.</Text>}
          {run.recording.foreign_samples_skipped > 0 && (
            <Text size="xs" c="orange">{run.recording.foreign_samples_skipped} samples of another revision were not recorded.</Text>
          )}
          {run.recording.fault && <Alert color="red" variant="light">{run.recording.fault}</Alert>}
          {run.review_summary && (
            <Alert color="indigo" variant="light" data-testid="review-summary" title="Review session: what was reviewed">
              <Text size="xs">
                Saved revision {run.review_summary.source_revision}: {run.review_summary.n_samples} imported samples
                {run.review_summary.first_source_timestamp_utc ? `, ${fmtTs(run.review_summary.first_source_timestamp_utc)} → ${fmtTs(run.review_summary.last_source_timestamp_utc ?? '')}` : ''}
                {run.review_summary.rail_temperature_c ? `; rail ${run.review_summary.rail_temperature_c.min.toFixed(2)}–${run.review_summary.rail_temperature_c.max.toFixed(2)} °C` : ''}
                {run.review_summary.upstream_pressure_bar ? `; upstream ${run.review_summary.upstream_pressure_bar.min.toFixed(2)}–${run.review_summary.upstream_pressure_bar.max.toFixed(2)} bar` : ''}.
                No new samples are recorded; the saved revision is the evidence and keeps its original timestamps.
              </Text>
            </Alert>
          )}
        </Stack>
      )}
    </Card>
  );
}

/** The actions the server offers for this run, none of them for a read-only (viewer) account. */
function useActions(run: LabRun): LabRun['actions'] {
  const { canWrite } = useAuth();
  return canWrite ? run.actions : { ...run.actions, confirm_checklist: false, start: false, pause: false, resume: false, finish: false, step_actions: false, notes: false };
}

function ChecklistAndControls({ ctx, run }: { ctx: RunContext; run: LabRun }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [finalNotes, setFinalNotes] = useState('');

  const act = async (what: string, fn: () => Promise<RunResult>) => {
    setBusy(what); setErr(null);
    const r = await fn();
    setBusy(null);
    if (r.ok) ctx.adopt(r.run);
    else { setErr(`${r.error.error}${r.error.missing ? ` (${r.error.missing.join(', ')})` : ''}`); void ctx.refresh(); }
  };
  const a = useActions(run);
  return (
    <Card withBorder aria-labelledby="h-check">
      <Title order={4} id="h-check" mb="xs">Pre-run checklist</Title>
      <Stack gap={6} data-testid="checklist">
        {run.checklist.map((i) => i.auto ? (
          <Group key={i.id} gap="xs" wrap="nowrap" align="flex-start">
            {i.ok ? <IconCheck size={16} color="var(--mantine-color-green-7)" aria-label="ok" /> : <IconAlertTriangle size={16} color="var(--mantine-color-red-7)" aria-label="not ok" />}
            <div>
              <Text size="sm" data-testid={`check-${i.id}`}>{i.label}</Text>
              {!i.ok && i.reason && <Text size="xs" c="red">{i.reason}</Text>}
            </div>
          </Group>
        ) : (
          <Checkbox key={i.id} label={i.label} checked={i.ok} data-testid={`check-${i.id}`}
            disabled={!a.confirm_checklist || busy !== null}
            onChange={(e) => act(`check-${i.id}`, () => runApi.checklist(run.run_id, i.id, e.currentTarget.checked))} />
        ))}
      </Stack>

      <Title order={5} mt="md" mb={4}>Run controls</Title>
      <Group gap="xs" wrap="wrap">
        <Button leftSection={<IconPlayerPlay size={16} />} disabled={!a.start || busy !== null} loading={busy === 'start'}
          onClick={() => act('start', () => runApi.start(run.run_id))}>
          {run.source.mode === 'CSV_IMPORT' ? 'Start review' : 'Start'}
        </Button>
        <Button variant="light" color="orange" leftSection={<IconPlayerPause size={16} />} disabled={!a.pause || busy !== null}
          onClick={() => act('pause', () => runApi.pause(run.run_id))}>Pause</Button>
        <Button variant="light" color="green" leftSection={<IconPlayerPlay size={16} />} disabled={!a.resume || busy !== null}
          onClick={() => act('resume', () => runApi.resume(run.run_id))}>Resume</Button>
        <Button variant="light" color="red" leftSection={<IconPlayerStop size={16} />} disabled={!a.finish || busy !== null}
          onClick={() => act('finish', () => runApi.finish(run.run_id, finalNotes))}>Finish run</Button>
      </Group>
      <Text size="xs" c="dimmed" mt={6}>
        Pause pauses this run's workflow only. The connection and the sample stream are separate and unaffected.
        {a.reasons.start && run.status === 'not_started' ? ` Start is unavailable: ${a.reasons.start}.` : ''}
      </Text>
      {(run.status === 'running' || run.status === 'paused') && (
        <Textarea mt="xs" label="Closing note (optional)" value={finalNotes} onChange={(e) => setFinalNotes(e.currentTarget.value)} autosize minRows={1} />
      )}
      {run.status === 'interrupted' && (
        <Alert mt="xs" color="red" variant="light" title="Run interrupted">
          The server restarted while this run was open. Its saved record is read-only; create a new run to continue.
        </Alert>
      )}
      {err && <Alert mt="xs" color="red" variant="light" icon={<IconAlertTriangle size={16} />} data-testid="action-error">{err}</Alert>}
    </Card>
  );
}

function CurrentStepCard({ ctx, run }: { ctx: RunContext; run: LabRun }) {
  const a = useActions(run);
  const idx = run.current_index ?? 0;
  const step: StepRecordDTO | undefined = run.protocol?.steps[idx];
  const [checked, setChecked] = useState<Record<string, boolean>>({});
  const [notes, setNotes] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const noteKey = useRef(newId());
  // Evidence ticks and step notes belong to one step of one run: clear them when either changes (derived during render).
  const stepKey = `${run.run_id}:${idx}`;
  const [seenKey, setSeenKey] = useState(stepKey);
  if (seenKey !== stepKey) { setSeenKey(stepKey); setChecked({}); setNotes(''); }
  if (!step) return null;

  const act = async (fn: () => Promise<RunResult>, after?: () => void) => {
    setBusy(true); setErr(null);
    const r = await fn();
    setBusy(false);
    if (r.ok) { ctx.adopt(r.run); after?.(); } else { setErr(r.error.error); void ctx.refresh(); }
  };
  // Protocol E: temperature and pressure are judged from the readings, never ticked by hand.
  const check = run.stage_check && run.stage_check.index === idx && step.status === 'active' && step.role !== 'baseline' && step.role !== 'finish' ? run.stage_check : null;
  const earlyEnd = !!check && !check.met && check.early_end_allowed && notes.trim() !== '';
  const evidence = step.required_evidence.filter((e) => e !== 'operator_confirmation' && !(step.role && (e === 'temperature_stable' || e === 'pressure_stable')));
  const allChecked = evidence.every((e) => e in step.evidence || checked[e]);
  const live = a.step_actions;
  const confirm = () => act(() => runApi.confirmStep(run.run_id, {
    evidence: Object.fromEntries(Object.entries(checked).filter(([, v]) => v).map(([k]) => [k, true])), notes: earlyEnd ? '' : notes, ...(earlyEnd ? { deviations: notes.trim() } : {}),
  }));
  return (
    <Card withBorder aria-labelledby="h-step">
      <Group justify="space-between" mb={4}>
        <Title order={4} id="h-step">Step {idx + 1}: {step.title}</Title>
        <Badge color={step.status === 'completed' ? 'green' : 'blue'} data-testid="step-status">{step.status}</Badge>
      </Group>
      <Text size="sm">{step.purpose}</Text>
      {step.target && (
        <Text size="sm" mt={4}>
          Target: {step.target.t_c !== null ? `${step.target.t_c.toFixed(2)} °C` : '—'}{step.target.p_bar !== null ? `, ${step.target.p_bar.toFixed(1)} bar abs` : ''}
          <Text span size="xs" c="dimmed"> (a target to observe, not a command)</Text>
        </Text>
      )}
      <Text size="xs" c="dimmed" mt={2}>Step times are the protocol's own; they are separate from the run elapsed time and the P-T plan clock.</Text>
      <Stack gap={4} mt="xs">
        {evidence.map((ev) => (
          <Checkbox key={ev} label={EVIDENCE_LABEL[ev as EvidenceKey] ?? ev} checked={ev in step.evidence || !!checked[ev]}
            disabled={ev in step.evidence || step.status === 'completed' || !live || busy}
            onChange={(e) => setChecked((c) => ({ ...c, [ev]: e.currentTarget.checked }))} />
        ))}
      </Stack>
      {check && <StageCheckPanel c={check} />}
      {step.role && run.source.mode === 'CSV_IMPORT' && (
        <Text size="xs" mt="xs">Imported data: mark where each stage starts on <Anchor component={Link} to="/pt-trajectory" size="xs">P-T Trajectory</Anchor>.</Text>
      )}
      <Textarea mt="xs" label={step.role ? 'Step notes (needed to skip a stage or end the hold early)' : 'Step notes'} value={notes} onChange={(e) => setNotes(e.currentTarget.value)} autosize minRows={1} disabled={!live || step.status === 'completed'} />
      <Group justify="space-between" mt="xs">
        <Group gap="xs">
          <Button variant="default" size="xs" disabled={!live || busy || idx === 0} onClick={() => act(() => runApi.stepNav(run.run_id, 'previous'))}>Previous</Button>
          <Button variant="default" size="xs" disabled={!live || busy || idx >= (run.protocol?.steps.length ?? 1) - 1 || !['completed', 'skipped'].includes(step.status)}
            onClick={() => act(() => runApi.stepNav(run.run_id, 'next'))}>Next</Button>
          {step.role && step.status === 'active' && (
            <Button variant="subtle" color="orange" size="xs" disabled={!live || busy || !notes.trim()} data-testid="skip-step"
              onClick={() => act(() => runApi.stepNav(run.run_id, 'skip', { reason: notes.trim() }))}>Skip with reason</Button>)}
        </Group>
        <Button size="xs" disabled={!live || busy || step.status === 'completed' || !allChecked || (!!check && !check.met && !earlyEnd)} onClick={confirm} data-testid="confirm-step">{earlyEnd ? 'End hold early' : 'Confirm step'}</Button>
      </Group>
      <Textarea mt="sm" label="Operator note (added to the run log)" value={note} onChange={(e) => setNote(e.currentTarget.value)} autosize minRows={1} disabled={!a.notes} />
      <Group justify="flex-end" mt={4}>
        <Button size="xs" variant="light" disabled={!a.notes || !note.trim() || busy} data-testid="add-note"
          onClick={() => act(() => runApi.note(run.run_id, note.trim(), noteKey.current), () => { setNote(''); noteKey.current = newId(); })}>Add note</Button>
      </Group>
      {!live && run.status === 'not_started' && <Text size="xs" c="dimmed" mt={4}>Steps and notes unlock when the run starts.</Text>}
      {!live && run.status === 'paused' && <Text size="xs" c="dimmed" mt={4}>The workflow is paused. Resume to confirm steps.</Text>}
      {err && <Alert mt="xs" color="red" variant="light" data-testid="step-error">{err}</Alert>}
    </Card>
  );
}

function RunLog({ run }: { run: LabRun }) {
  const rows = useMemo(() => [...run.events].reverse(), [run.events]);
  return (
    <Card withBorder aria-labelledby="h-log">
      <Group justify="space-between" mb="xs" wrap="wrap">
        <Title order={4} id="h-log">Run log</Title>
        <Group gap="md" wrap="wrap" data-testid="run-links">
          <Anchor component={Link} to="/" size="sm">Overview</Anchor>
          <Anchor component={Link} to="/pt-trajectory" size="sm">P-T Trajectory</Anchor>
          {run.experiment_id ? (
            <Anchor component={Link} to={`/experiments/${run.run_id}`} size="sm" data-testid="open-portal">
              Experimental Portal record <IconExternalLink size={12} style={{ verticalAlign: 'middle' }} />
            </Anchor>
          ) : <Text size="sm" c="dimmed">No portal record</Text>}
          {run.experiment_id && (
            <Anchor component={Link} to={`/experiments/${run.run_id}?tab=review`} size="sm" fw={run.status === 'ended' ? 700 : undefined} data-testid="open-run-review">
              {run.status === 'ended' ? 'Review this run (Run Review)' : 'Run Review'}
            </Anchor>
          )}
          <Anchor href={`/api/protocols/runs/${run.run_id}/export/summary`} target="_blank" size="sm">Summary</Anchor>
          <Anchor href={`/api/protocols/runs/${run.run_id}/export/json`} target="_blank" size="sm">JSON</Anchor>
        </Group>
      </Group>
      {rows.length === 0 ? <Text size="sm" c="dimmed">No events yet.</Text> : (
        <div style={{ overflowX: 'auto' }}>
          <Table withTableBorder style={{ fontSize: 13 }} aria-label="Run log" data-testid="run-log">
            <Table.Thead><Table.Tr><Table.Th w={190}>Server time</Table.Th><Table.Th w={130}>Event</Table.Th><Table.Th>Detail</Table.Th></Table.Tr></Table.Thead>
            <Table.Tbody>
              {rows.map((e) => (
                <Table.Tr key={e.id} data-testid={`log-${e.kind}`}>
                  <Table.Td>{fmtTs(e.ts_utc)}</Table.Td>
                  <Table.Td><IconCircle size={8} /> {e.kind.replace(/_/g, ' ')}</Table.Td>
                  <Table.Td>{eventText(e)}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </div>
      )}
    </Card>
  );
}
