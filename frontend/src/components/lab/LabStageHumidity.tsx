/** Stage Humidity: the stage purge controller's surface temperatures against the cover dew/frost point, the smallest
 * margin and the probe that sets it, valve command beside measured flow, faults, and how well each reading is timed.
 * "Dry" is shown only when the board says so: never while a fault stands or a probe is not reading fresh. */
import { useEffect, useState } from 'react';
import { Alert, Badge, Card, Grid, Group, SimpleGrid, Stack, Table, Text, Title } from '@mantine/core';
import type { LabRun } from '../../types/runControl';
import { get } from '../../utils/api';
import { clock, readout, series, useLabData, useLabWindow, type LabHistory } from './data';
import { LabChart } from './LabChart';
import { DeviceCard, LinkedMoment, PageHead, RecordedBy, Stat, ThermalTabs } from './parts';

const MODES = ['Off', 'Manual low purge', 'Auto'];
const PHASES = ['Idle', 'Manual', 'Pre-purge', 'Ready to cool', 'Cold hold', 'Warm-up purge', 'Done'];
const PROBE_NAMES: Record<number, string> = { 1: 'Block surface (s1)', 2: 'Surface 2', 3: 'Surface 3' };
const PROBE_KEYS: [string, string][] = [['s1', 'Block surface'], ['s2', 'Surface 2'], ['s3', 'Surface 3'], ['air', 'Cover air T/RH'],
  ['room', 'Room T/RH'], ['flow', 'Purge flow']];
const TIMED = ['stage_block_surface_c', 'enclosure_rh_pct', 'purge_slpm', 'te_control_temp_c'];
const TIMED_LABEL: Record<string, string> = { stage_block_surface_c: 'Block surface (purge board)', enclosure_rh_pct: 'Cover RH (purge board)',
  purge_slpm: 'Purge flow (purge board)', te_control_temp_c: 'Cold block (TE controller)' };

/** The controller writes flags as 0/1 (or yes/no); unknown stays a dash. */
const yesNo = (v: string | undefined) => (v === undefined ? '—' : ['1', 'yes', 'true', 'True'].includes(v) ? 'Yes' : ['0', 'no', 'false', 'False'].includes(v) ? 'No' : v);
const num = (v: number | null, d: number) => (v === null ? '—' : v.toFixed(d).replace('-', '−'));

interface Stats { median: number | null; p95: number | null; max: number | null }
interface ChannelTiming { n_valid_readings: number; update_interval_s: Stats; latency_s: Stats; n_delayed: number; gaps: unknown[];
  clock_uncertainty_ms_max: number | null; time_basis: string[] }
interface Timing { channels: Record<string, ChannelTiming>; uncertainty_note: string; labspec: { n_spectra: number; n_arrival_time_only: number } | null }

/** The board's state, from the newest valid readings. A code that is not reading fresh is null, never a remembered value. */
function boardState(history: LabHistory | null, offline: boolean) {
  const code = (ch: string) => readout(history, ch, offline).value;
  return { mode: code('purge_mode_code'), phase: code('purge_phase_code'), valve: code('purge_valve_cmd'), confirmed: code('purge_flow_confirmed'),
    faults: code('purge_fault_count'), dry: code('purge_dry'), hostLost: code('purge_host_lost'), probe: code('stage_margin_probe') };
}

function stageStatus(s: ReturnType<typeof boardState>): { color: string; text: string } {
  if (s.mode === null) return { color: 'gray', text: 'No reading from the purge controller' };
  if (s.faults !== null && s.faults > 0) return { color: 'red', text: `Fault${s.faults > 1 ? 's' : ''} active: not shown as dry` };
  if (s.dry === 1) return { color: 'green', text: 'Dry: every surface above its dew/frost point by the margin' };
  return { color: 'orange', text: 'Not confirmed dry: margin below threshold or not yet known' };
}

export function LabStageHumidity({ run }: { run: LabRun | null }) {
  const [seconds, setSeconds] = useLabWindow();
  const { history, instruments, savedId, offline, finishedId, showView, at, recorded } = useLabData(seconds, run);
  const [timing, setTiming] = useState<Timing | null>(null);
  useEffect(() => {
    let alive = true;
    const read = () => get<Timing>('/api/lab/timing', savedId ? { run: savedId } : { seconds: Math.min(seconds, 900) })
      .then((t) => { if (alive) setTiming(t); }).catch(() => { if (alive) setTiming(null); });
    read();
    const id = savedId ? undefined : setInterval(read, 5000);
    return () => { alive = false; clearInterval(id); };
  }, [seconds, savedId]);

  const purge = instruments?.purge;
  const s = boardState(history, offline);
  const status = stageStatus(s);
  const margin = readout(history, 'stage_min_margin_k', offline);
  const unc = readout(history, 'stage_margin_unc_k', offline);
  const block = readout(history, 'stage_block_surface_c', offline);
  const dew = readout(history, 'enclosure_dewpoint_c', offline);
  const frost = readout(history, 'enclosure_frostpoint_c', offline);
  const air = readout(history, 'enclosure_air_c', offline);
  const rh = readout(history, 'enclosure_rh_pct', offline);
  const roomDew = readout(history, 'room_dewpoint_c', offline);
  const flow = readout(history, 'purge_slpm', offline);
  const times = history?.points.map((p) => p.t) ?? [];
  const to = history?.now ?? 0;
  const from = savedId ? times[0] ?? to : to - seconds;
  const faultText = !savedId && purge?.details?.Faults && purge.details.Faults !== 'none' ? purge.details.Faults : null;
  const probeName = s.probe ? PROBE_NAMES[s.probe] ?? `probe ${s.probe}` : null;
  const location = (key: string) => purge?.probes?.[key] || 'location not recorded';
  // events belong to the run shown: in a saved view, only when it is the selected run
  const events = (savedId && savedId !== run?.run_id ? [] : run?.events ?? []).filter((e) => e.kind.startsWith('purge_') || e.kind === 'data_gap' || e.kind === 'data_resumed').slice(-12).reverse();

  return (
    <Stack gap="md" data-testid="lab-stage-humidity">
      <PageHead title="Stage Humidity" subtitle="Frost and condensation margin under the humidity cover, and the dry-air purge." action="Stage Purge" page="purge"
        seconds={seconds} onSeconds={setSeconds} savedId={savedId} offline={offline} finishedId={finishedId} showView={showView} />
      <ThermalTabs active="humidity" />
      <RecordedBy recorded={recorded} savedId={savedId} />
      <LinkedMoment at={at} from={from} to={to} />
      <Alert color={status.color} variant="light" data-testid="stage-status" title={status.text}>
        {faultText ?? (s.hostLost === 1 ? 'The board reports it has lost the Lab Controller link; it keeps its mode.' :
          s.mode === null ? 'Connect the stage purge controller in the Lab Controller (Stage Purge page).' :
            `${MODES[s.mode] ?? `mode ${s.mode}`}${s.mode === 2 && s.phase !== null ? ` · ${PHASES[s.phase] ?? `phase ${s.phase}`}` : ''}`)}
      </Alert>
      <SimpleGrid cols={{ base: 2, md: 4 }}>
        <Stat id="stage-margin" label="Smallest dew/frost margin" value={num(margin.value, 1)} unit="K"
          note={margin.note ?? `${probeName ? `Set by ${probeName}` : 'Probe not reported'}${unc.value !== null ? ` · ±${unc.value.toFixed(1)} K` : ''}`} />
        <Stat id="stage-block" label="Block surface temperature" value={num(block.value, 2)} unit="°C" note={block.note ?? `PT100 · ${location('s1')}`} />
        <Stat id="stage-dew" label="Cover dew / frost point" value={`${num(dew.value, 1)} / ${num(frost.value, 1)}`} unit="°C"
          note={dew.note ?? `Air ${num(air.value, 1)} °C · ${num(rh.value, 1)} %RH · room dew point ${roomDew.value === null ? 'not measured' : `${num(roomDew.value, 1)} °C`}`} />
        <Stat id="stage-flow" label="Purge flow (measured)" value={num(flow.value, 2)} unit="sL/min"
          note={flow.note ?? `Valve commanded ${s.valve === null ? '—' : s.valve ? 'open' : 'closed'}${s.valve === 1 && s.confirmed === 0 ? ' · airflow not confirmed' : ''}`} />
      </SimpleGrid>
      <Grid>
        <Grid.Col span={{ base: 12, md: 8 }}>
          <Card withBorder radius="md" p="md">
            <Title order={4} mb="xs">Surfaces against the cover dew and frost point · °C</Title>
            <LabChart testId="lab-chart-stage" times={times} from={from} to={to} marker={at} series={[
              { label: 'Block surface', color: '#1c7ed6', values: series(history, 'stage_block_surface_c') },
              { label: 'Surface 2', color: '#e8590c', values: series(history, 'stage_surface_2_c') },
              { label: 'Surface 3', color: '#0ca678', values: series(history, 'stage_surface_3_c') },
              { label: 'Cover dew point', color: '#7048a8', dashed: true, values: series(history, 'enclosure_dewpoint_c') },
              { label: 'Cover frost point', color: '#c2255c', dashed: true, values: series(history, 'enclosure_frostpoint_c') },
              { label: 'Room dew point', color: '#9c6f00', dashed: true, values: series(history, 'room_dewpoint_c') },
            ]} />
            <Title order={4} mt="md" mb="xs">Purge flow (measured) · sL/min</Title>
            <LabChart testId="lab-chart-purge-flow" times={times} from={from} to={to} marker={at} series={[
              { label: 'Measured flow', color: '#1c7ed6', values: series(history, 'purge_slpm') },
            ]} />
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 4 }}>
          <DeviceCard title="Stage purge controller" instrument={purge} stale={s.mode === null} linkText="Open Stage Purge" page="purge" recorded={!!savedId}
            rows={[['Mode', s.mode === null ? '—' : MODES[s.mode] ?? String(s.mode)], ['Auto phase', s.phase === null ? '—' : PHASES[s.phase] ?? String(s.phase)],
              ['Valve command', s.valve === null ? '—' : s.valve ? 'Open' : 'Closed'], ['Airflow confirmed', s.confirmed === null ? '—' : s.confirmed ? 'Yes' : 'No'],
              ['Auto commissioned', yesNo(purge?.details?.['Auto commissioned'])], ['Last valid sample', clock(margin.collected ?? block.collected)]]}>
            {faultText && <Alert color="red" variant="light" mb="sm" title="Faults" data-testid="stage-faults">{faultText}</Alert>}
          </DeviceCard>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder radius="md" p="md" h="100%">
            <Title order={4} mb="xs">Probe locations</Title>
            <Table data-testid="stage-probes" fz="sm">
              <Table.Tbody>
                {PROBE_KEYS.map(([k, name]) => <Table.Tr key={k}><Table.Td>{name}</Table.Td><Table.Td c={purge?.probes?.[k] ? undefined : 'dimmed'}>{location(k)}</Table.Td></Table.Tr>)}
              </Table.Tbody>
            </Table>
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder radius="md" p="md" h="100%" data-testid="stage-timing">
            <Title order={4} mb="xs">Update interval and timing</Title>
            <Table fz="sm">
              <Table.Thead><Table.Tr><Table.Th>Channel</Table.Th><Table.Th>Interval median / p95</Table.Th><Table.Th>Delayed</Table.Th><Table.Th>Time from</Table.Th></Table.Tr></Table.Thead>
              <Table.Tbody>
                {TIMED.map((ch) => {
                  const t = timing?.channels[ch];
                  return (
                    <Table.Tr key={ch}>
                      <Table.Td>{TIMED_LABEL[ch]}</Table.Td>
                      <Table.Td>{t?.update_interval_s.median != null ? `${t.update_interval_s.median.toFixed(2)} / ${t.update_interval_s.p95?.toFixed(2)} s` : 'no readings'}</Table.Td>
                      <Table.Td>{t ? t.n_delayed : '—'}</Table.Td>
                      <Table.Td>{t ? (t.time_basis.includes('device_acquisition') ? `board clock ±${t.clock_uncertainty_ms_max?.toFixed(0) ?? '?'} ms` : 'host receipt') : '—'}</Table.Td>
                    </Table.Tr>
                  );
                })}
              </Table.Tbody>
            </Table>
            <Text size="xs" c="dimmed" mt="xs">{timing?.uncertainty_note ?? 'Timing unavailable.'}</Text>
            {timing?.labspec && timing.labspec.n_arrival_time_only > 0 && (
              <Text size="xs" c="orange" mt={4}>{timing.labspec.n_arrival_time_only} of {timing.labspec.n_spectra} LabSpec spectra are timed by file arrival only.</Text>
            )}
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder radius="md" p="md" h="100%">
            <Title order={4} mb="xs">Purge events</Title>
            {events.length === 0 ? <Text size="sm" c="dimmed">{run ? 'No purge events recorded in this run.' : 'No run selected.'}</Text> : (
              <Stack gap={4} data-testid="stage-events">
                {events.map((e) => (
                  <Group key={e.id} justify="space-between" wrap="nowrap">
                    <Text size="sm">{e.kind.replace(/^purge_/, '').replace(/_/g, ' ')}{e.detail.text ? ` · ${String(e.detail.text)}` : e.detail.source ? ` · ${String(e.detail.source)}` : ''}</Text>
                    <Text size="xs" c="dimmed">{new Date(e.ts_utc).toLocaleTimeString()}</Text>
                  </Group>
                ))}
              </Stack>
            )}
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder radius="md" p="md" h="100%" data-testid="stage-unavailable">
            <Title order={4} mb="xs">Not connected</Title>
            <Stack gap={6}>
              <Group justify="space-between"><Text size="sm">Chiller (heat-sink circuit)</Text><Badge color="gray" variant="light">No readback</Badge></Group>
              <Group justify="space-between"><Text size="sm">ISCO CO₂ pump pressure (the pump's own read-back)</Text><Badge color="gray" variant="light">No driver</Badge></Group>
              <Group justify="space-between"><Text size="sm">Reactor pressure</Text><Badge color="gray" variant="light">DAQ unverified</Badge></Group>
            </Stack>
            <Text size="xs" c="dimmed" mt="xs">ISCO pump pressure is not reactor pressure; neither is shown until a verified source is connected.</Text>
          </Card>
        </Grid.Col>
      </Grid>
    </Stack>
  );
}
