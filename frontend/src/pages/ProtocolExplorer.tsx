/** Experimental Protocol Explorer — guided, monitoring-only execution of the four
 * MH-100 protocol templates (Chen 2017 reference, MH-100 continuous-flow, phase
 * equilibrium, growth/propagation). Nothing on this page sends a command to any
 * instrument: pressure, temperature, and flow changes happen manually at the
 * instrument; this page only records what the operator observed and confirmed.
 */
import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Stack, Title, Text, Card, Group, Badge, Button, Select, NumberInput,
  Progress, Textarea, Alert, Grid, Divider, ActionIcon, Tooltip, Checkbox, Loader,
} from '@mantine/core';
import {
  IconPlayerPlay, IconPlayerPause, IconPlayerStop, IconChevronLeft, IconChevronRight,
  IconAlertTriangle, IconDownload, IconFlask,
} from '@tabler/icons-react';
import { notifications } from '@mantine/notifications';
import { VideoStream } from '../components/VideoStream';
import { TimeChart } from '../components/TimeChart';
import type { Series } from '../components/TimeChart';
import { protocolApi } from '../utils/api';
import type {
  ProtocolId, ProtocolTemplateMeta, ProtocolRunDTO, StepRecordDTO, TelemetryFrame, Mode, EvidenceKey,
} from '../types';

interface Props {
  frames: TelemetryFrame[];
  mode: Mode;
}

const CHEN_SUBCOOLING_OPTIONS = [1, 2, 3, 4].map((k) => ({ value: String(k), label: `${k} K` }));

const TP_SERIES: Series[] = [
  { label: 'T fluid (est)', unit: '°C', color: '#e03131', channel: 't_fluid_est_c' },
  { label: 'T eq (model)', unit: '°C', color: '#1c7ed6', channel: 't_eq_c' },
  { label: 'P upstream', unit: 'bar', color: '#f08c00', channel: 'p_up_bar' },
];

const EVIDENCE_LABEL: Record<EvidenceKey, string> = {
  microscope_observation: 'Microscope observation',
  raman_confirmation: 'Raman confirmation',
  video_analysis: 'Video / front-tracking analysis',
  temperature_stable: 'Temperature stable at target',
  pressure_stable: 'Pressure stable at target',
  equilibrium_replicate: 'Equilibrium replicate recorded',
  operator_confirmation: 'Operator confirmation',
};

export function ProtocolExplorer({ frames, mode }: Props) {
  const [templates, setTemplates] = useState<ProtocolTemplateMeta[]>([]);
  const [templateId, setTemplateId] = useState<ProtocolId>('B');
  const [pressureBar, setPressureBar] = useState<number>(50.0);
  const [subcoolingK, setSubcoolingK] = useState<number>(3.0);
  const [chenPressures, setChenPressures] = useState<number[]>([]);
  const [experimentId, setExperimentId] = useState<string>('');

  const [run, setRun] = useState<ProtocolRunDTO | null>(null);
  const [busy, setBusy] = useState(false);
  const [noteDraft, setNoteDraft] = useState('');
  const [microscopeNote, setMicroscopeNote] = useState('');
  const [deviationDraft, setDeviationDraft] = useState('');
  const [evidenceChecks, setEvidenceChecks] = useState<Record<string, boolean>>({});

  const latest = frames.length > 0 ? frames[frames.length - 1] : null;

  useEffect(() => {
    protocolApi.listTemplates().then((r) => setTemplates(r.templates as ProtocolTemplateMeta[])).catch(() => {});
    protocolApi.chenPressures().then((r) => setChenPressures(r.pressures_bar)).catch(() => {});
  }, []);

  const template = useMemo(() => templates.find((t) => t.id === templateId) ?? null, [templates, templateId]);

  const refreshRun = useCallback(async (runId: string) => {
    try {
      const r = await protocolApi.getRun(runId);
      setRun(r.run as ProtocolRunDTO);
    } catch { /* ignore */ }
  }, []);

  const createRun = async () => {
    setBusy(true);
    try {
      const body: Record<string, unknown> = {
        template_id: templateId,
        experiment_id: experimentId || undefined,
      };
      if (templateId === 'A') {
        body.pressure_bar = pressureBar;
        body.subcooling_k = subcoolingK;
      } else if (templateId === 'B' || templateId === 'D') {
        body.pressure_bar = pressureBar;
        body.subcooling_k = subcoolingK;
      } else if (templateId === 'C') {
        body.pressure_bar = pressureBar;
      }
      const r = await protocolApi.createRun(body);
      const newRun = r.run as ProtocolRunDTO;
      setRun(newRun);
      setEvidenceChecks({});
      notifications.show({ message: `Run ${newRun.run_id} created (${newRun.template.name})`, color: 'blue' });
    } catch (e) {
      notifications.show({ message: `Could not create run: ${e}`, color: 'red' });
    }
    setBusy(false);
  };

  const act = async (fn: () => Promise<{ run: unknown }>) => {
    setBusy(true);
    try {
      const r = await fn();
      setRun(r.run as ProtocolRunDTO);
      setEvidenceChecks({});
      setNoteDraft('');
      setDeviationDraft('');
      setMicroscopeNote('');
    } catch (e) {
      notifications.show({ message: String(e), color: 'red' });
    }
    setBusy(false);
  };

  if (!run) {
    return (
      <Stack gap="md">
        <Title order={3}>Experimental Protocol Explorer</Title>
        <Text c="dimmed" size="sm">
          Select a protocol template and starting condition, then create a guided run. This module is
          monitoring-only: it records what you observe and confirm — it never commands the pumps, TEC,
          or back-pressure regulator.
        </Text>
        <Card withBorder p="md">
          <Stack gap="sm">
            <Select
              label="Protocol template"
              data={templates.map((t) => ({ value: t.id, label: `${t.id} — ${t.name}` }))}
              value={templateId}
              onChange={(v) => v && setTemplateId(v as ProtocolId)}
            />
            {template && (
              <Alert color={template.historical_reference ? 'yellow' : 'blue'} variant="light">
                {template.summary}
                {template.historical_reference && (
                  <Text size="xs" mt={4} fw={600}>
                    Historical reference only — not an approved MH-100 operating procedure.
                  </Text>
                )}
              </Alert>
            )}
            {templateId === 'A' ? (
              <Select
                label="Published pressure (Chen 2017 Table 1)"
                data={chenPressures.map((p) => ({ value: String(p), label: `${p} bar` }))}
                value={String(pressureBar)}
                onChange={(v) => v && setPressureBar(Number(v))}
              />
            ) : (
              <NumberInput
                label="Pressure (bar abs)"
                value={pressureBar}
                onChange={(v) => setPressureBar(Number(v) || 0)}
                min={1} max={150} step={0.5}
              />
            )}
            {templateId !== 'C' && (
              <Select
                label="Target subcooling"
                data={CHEN_SUBCOOLING_OPTIONS}
                value={String(subcoolingK)}
                onChange={(v) => v && setSubcoolingK(Number(v))}
              />
            )}
            <Textarea
              label="Linked experiment ID (optional)"
              placeholder="paste an experiment id from the Experiments page"
              value={experimentId}
              onChange={(e) => setExperimentId(e.currentTarget.value)}
              autosize minRows={1}
            />
            <Group justify="flex-end">
              <Button leftSection={<IconFlask size={16} />} loading={busy} onClick={createRun}>
                Create guided run
              </Button>
            </Group>
          </Stack>
        </Card>
      </Stack>
    );
  }

  const step: StepRecordDTO = run.steps[run.current_index];
  const stepNum = run.current_index + 1;
  const total = run.steps.length;

  const toggleEvidence = (key: string) => setEvidenceChecks((c) => ({ ...c, [key]: !c[key] }));

  const attachCheckedEvidence = async () => {
    for (const [key, checked] of Object.entries(evidenceChecks)) {
      if (checked && key !== 'operator_confirmation' && !(key in step.evidence)) {
        let payload: unknown = true;
        if (key === 'microscope_observation') payload = microscopeNote || 'observed';
        if (key === 'temperature_stable') payload = { t_fluid_est_c: latest?.values['t_fluid_est_c']?.value ?? null };
        if (key === 'pressure_stable') payload = { p_up_bar: latest?.values['p_up_bar']?.value ?? null };
        await protocolApi.attachEvidence(run.run_id, key, payload);
      }
    }
  };

  const confirmStep = async () => {
    setBusy(true);
    try {
      await attachCheckedEvidence();
      const r = await protocolApi.confirm(run.run_id, true, noteDraft, deviationDraft);
      setRun(r.run as ProtocolRunDTO);
      setEvidenceChecks({});
      setNoteDraft('');
      setDeviationDraft('');
    } catch (e) {
      notifications.show({ message: String(e), color: 'red' });
    }
    setBusy(false);
  };

  const requiredChecked = step.required_evidence
    .filter((e) => e !== 'operator_confirmation')
    .every((e) => e in step.evidence || evidenceChecks[e]);

  return (
    <Stack gap="md">
      <Group justify="space-between" wrap="wrap">
        <Group gap="xs">
          <Title order={3}>Experimental Protocol Explorer</Title>
          <Badge color={run.template.historical_reference ? 'yellow' : 'blue'}>{run.template.name}</Badge>
          <Badge variant="light">{run.status}</Badge>
          {run.experiment_id && <Badge variant="outline">exp: {run.experiment_id}</Badge>}
        </Group>
        <Group gap="xs">
          <Tooltip label="Export run JSON">
            <ActionIcon component="a" href={protocolApi.exportUrl(run.run_id)} variant="light" target="_blank">
              <IconDownload size={16} />
            </ActionIcon>
          </Tooltip>
          {run.status === 'running' && (
            <ActionIcon color="orange" variant="light" onClick={() => act(() => protocolApi.pause(run.run_id))} title="Pause">
              <IconPlayerPause size={16} />
            </ActionIcon>
          )}
          {run.status === 'paused' && (
            <ActionIcon color="green" variant="light" onClick={() => act(() => protocolApi.resume(run.run_id))} title="Resume">
              <IconPlayerPlay size={16} />
            </ActionIcon>
          )}
          {run.status !== 'ended' && (
            <ActionIcon color="red" variant="light" onClick={() => act(() => protocolApi.end(run.run_id))} title="End experiment">
              <IconPlayerStop size={16} />
            </ActionIcon>
          )}
          <Button variant="subtle" size="xs" onClick={() => setRun(null)}>New run</Button>
        </Group>
      </Group>

      {run.template.historical_reference && (
        <Alert color="yellow" icon={<IconAlertTriangle size={16} />}>
          {run.template.safety_note}
        </Alert>
      )}
      {!run.template.historical_reference && (
        <Alert color="blue" variant="light" icon={<IconAlertTriangle size={16} />}>
          {run.template.safety_note}
        </Alert>
      )}

      <Group gap="xs">
        <Text size="sm" c="dimmed">Step {stepNum} of {total}</Text>
        <Progress value={run.progress.fraction * 100} style={{ flex: 1 }} />
        <Badge color={mode === 'SIMULATION' ? 'yellow' : mode === 'REPLAY' ? 'blue' : 'green'}>{mode}</Badge>
      </Group>

      <Grid>
        <Grid.Col span={{ base: 12, lg: 7 }}>
          <Card withBorder p="md">
            <Stack gap="xs">
              <Group justify="space-between">
                <Title order={4}>{step.title}</Title>
                <Badge color={step.status === 'completed' ? 'green' : step.status === 'skipped' ? 'gray' : 'blue'}>
                  {step.status}
                </Badge>
              </Group>
              {step.historical_reference_only && (
                <Badge color="yellow" variant="light" size="sm" style={{ alignSelf: 'flex-start' }}>
                  historical reference — not validated for MH-100
                </Badge>
              )}
              <Text size="sm"><b>Purpose:</b> {step.purpose}</Text>
              <Text size="sm" c="dimmed"><b>Scientific basis:</b> {step.scientific_basis}</Text>
              {step.target && (
                <Group gap="lg">
                  {step.target.t_c !== null && (
                    <Text size="sm">
                      Target temperature: <b>{step.target.t_c.toFixed(2)} °C</b>{' '}
                      <Text span size="xs" c="dimmed">({step.target.label}, {step.target.t_eq_source || 'fixed'})</Text>
                    </Text>
                  )}
                  {step.target.p_bar !== null && (
                    <Text size="sm">Pressure: <b>{step.target.p_bar.toFixed(1)} bar abs</b></Text>
                  )}
                </Group>
              )}
              {step.measurement_requirements.length > 0 && (
                <Text size="xs" c="dimmed">
                  Measurements: {step.measurement_requirements.join(', ')}
                </Text>
              )}
              <Text size="sm"><b>Expected observations:</b> {step.expected_observations}</Text>
              {step.apparatus_note && (
                <Text size="xs" c="dimmed" fs="italic">{step.apparatus_note}</Text>
              )}

              <Divider label="Required evidence" labelPosition="left" my={4} />
              <Stack gap={6}>
                {step.required_evidence.map((ev) => {
                  const attached = ev in step.evidence;
                  return (
                    <Group key={ev} gap="xs" wrap="nowrap">
                      <Checkbox
                        checked={attached || !!evidenceChecks[ev]}
                        disabled={attached || step.status === 'completed'}
                        onChange={() => toggleEvidence(ev)}
                        label={EVIDENCE_LABEL[ev] ?? ev}
                      />
                      {attached && <Badge size="xs" color="green">attached</Badge>}
                    </Group>
                  );
                })}
              </Stack>
              {step.required_evidence.includes('microscope_observation') && step.status !== 'completed' && (
                <Textarea
                  label="Microscope observation notes"
                  placeholder="What did you see? (crystal onset, front shape, film thickness, etc.)"
                  value={microscopeNote}
                  onChange={(e) => setMicroscopeNote(e.currentTarget.value)}
                  autosize minRows={2}
                />
              )}

              <Textarea
                label="Operator notes"
                value={noteDraft}
                onChange={(e) => setNoteDraft(e.currentTarget.value)}
                autosize minRows={2}
                disabled={step.status === 'completed'}
              />
              <Textarea
                label="Deviations from protocol (if any)"
                value={deviationDraft}
                onChange={(e) => setDeviationDraft(e.currentTarget.value)}
                autosize minRows={1}
                disabled={step.status === 'completed'}
              />

              {step.notes && <Text size="xs" c="dimmed">Recorded notes: {step.notes}</Text>}
              {step.deviations && <Text size="xs" c="orange">Recorded deviations: {step.deviations}</Text>}

              <Group justify="space-between" mt="xs">
                <Group gap="xs">
                  <Button
                    variant="default" leftSection={<IconChevronLeft size={16} />}
                    disabled={run.current_index === 0 || busy}
                    onClick={() => act(() => protocolApi.previous(run.run_id))}
                  >
                    Previous
                  </Button>
                  <Button
                    variant="default" rightSection={<IconChevronRight size={16} />}
                    disabled={run.current_index >= total - 1 || busy || (step.status !== 'completed' && step.status !== 'skipped')}
                    onClick={() => act(() => protocolApi.next(run.run_id))}
                  >
                    Next
                  </Button>
                </Group>
                <Group gap="xs">
                  <Button
                    variant="subtle" color="gray" size="xs"
                    disabled={step.status === 'completed' || busy}
                    onClick={() => act(() => protocolApi.skip(run.run_id, noteDraft || 'skipped by operator'))}
                  >
                    Skip step
                  </Button>
                  <Button
                    disabled={step.status === 'completed' || !requiredChecked || busy}
                    loading={busy}
                    onClick={confirmStep}
                  >
                    Confirm step complete
                  </Button>
                </Group>
              </Group>
              {!requiredChecked && step.status !== 'completed' && (
                <Text size="xs" c="dimmed">
                  All required evidence above must be checked before this step can be confirmed. A temperature
                  or pressure reading matching the target is never, on its own, enough.
                </Text>
              )}
            </Stack>
          </Card>

          <Card withBorder p="sm" mt="md">
            <TimeChart frames={frames} series={TP_SERIES} title="Temperature / pressure trend" height={220} />
          </Card>
        </Grid.Col>

        <Grid.Col span={{ base: 12, lg: 5 }}>
          <Stack gap="md">
            <Card withBorder p="sm">
              <Text size="sm" fw={600} mb={4}>Live microscope</Text>
              <VideoStream mode={mode} width={520} height={360} />
            </Card>
            <Card withBorder p="sm">
              <Group justify="space-between">
                <Text size="sm" fw={600}>Raman status</Text>
                <Badge variant="light">{latest?.values['hydrate_status']?.kind ?? 'unknown'}</Badge>
              </Group>
              <Text size="xs" c="dimmed">
                hydrate_status = {latest?.values['hydrate_status']?.value ?? '—'} (0 none, 1 optical change, 2 Raman-confirmed)
              </Text>
            </Card>
          </Stack>
        </Grid.Col>
      </Grid>
    </Stack>
  );
}
