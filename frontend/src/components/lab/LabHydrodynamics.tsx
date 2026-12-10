/** Hydrodynamics fed by Lab Controller. The configured rate, the pump-reported current rate and the measured mass flow
 * are three different quantities and are never merged. */
import { useState } from 'react';
import { Badge, Button, Card, Grid, Group, SimpleGrid, Stack, Table, Text, Title } from '@mantine/core';
import { readAt, timeBreaks, type CursorRead } from './chartMath';
import type { LabRun } from '../../types/runControl';
import { readout, series, useLabData, useLabWindow } from './data';
import { LabChart } from './LabChart';
import { DeviceCard, LinkedMoment, PageHead, RecordedBy, Stat } from './parts';

const signed = (v: number | null, digits: number) => (v === null ? '—' : v.toFixed(digits).replace('-', '−'));
const compact = (v: number | null) => (v === null ? '—' : String(+v.toFixed(3)).replace('-', '−'));
const STATES = ['Idle', 'Infusing', 'Withdrawing', 'Stalled'];
const RATE = 'pump_rate_h2o_ul_min', FLOW = 'bronkhorst_water_mass_flow';
const TIMES = [RATE, FLOW];
/** Wall-clock time to a tenth of a second: two instruments read within a second of each other must not look simultaneous. */
const tenth = (unix: number) => {
  const d = new Date(unix * 1000);
  return `${d.toLocaleTimeString([], { hour12: false })}.${Math.floor((unix % 1) * 10)}`;
};

function CursorRow({ name, unit, read, digits, testId }: { name: string; unit: string; read: CursorRead | null; digits: number; testId: string }) {
  // no cursor: the row keeps its place, so the charts below never move under the pointer
  if (!read) {
    return <Table.Tr data-testid={`${testId}-idle`}><Table.Td>{name}</Table.Td><Table.Td c="dimmed">—</Table.Td><Table.Td c="dimmed">—</Table.Td><Table.Td c="dimmed">—</Table.Td></Table.Tr>;
  }
  const cells = read.state === 'reading'
    ? [`${read.value.toFixed(digits).replace('-', '−')} ${unit}`, read.collected !== null ? tenth(read.collected) : 'not reported', tenth(read.frame)]
    : read.state === 'gap' ? ['No valid reading (gap)', '—', tenth(read.frame)]
      : read.state === 'no-sample' ? ['No sample (gap)', '—', read.since !== null ? `last ${tenth(read.since)}` : '—']
        : ['Outside the data', '—', '—'];
  return (
    <Table.Tr data-testid={testId} data-state={read.state}>
      <Table.Td>{name}</Table.Td>
      <Table.Td><Text size="sm" fw={read.state === 'reading' ? 600 : 400} c={read.state === 'reading' ? undefined : 'orange.8'}>{cells[0]}</Text></Table.Td>
      <Table.Td>{cells[1]}</Table.Td>
      <Table.Td>{cells[2]}</Table.Td>
    </Table.Tr>
  );
}

export function LabHydrodynamics({ run }: { run: LabRun | null }) {
  const [seconds, setSeconds] = useLabWindow();
  const { history, instruments, savedId, offline, finishedId, showView, at, recorded } = useLabData(seconds, run, TIMES);
  // One time cursor for both charts: hover moves it, a click pins it until cleared.
  const [hover, setHover] = useState<number | null>(null);
  const [pinned, setPinned] = useState<number | null>(null);
  const cursor = hover ?? pinned;
  const onCursor = (t: number | null, pin: boolean) => { if (pin) setPinned(t); else setHover(t); };
  const rate = readout(history, 'pump_rate_h2o_ul_min', offline);
  const set = readout(history, 'pump_infuse_rate_set_ul_min', offline);
  const volume = readout(history, 'pump_volume_ul', offline);
  const state = readout(history, 'pump_state_code', offline);
  const flow = readout(history, 'bronkhorst_water_mass_flow', offline);
  const meterT = readout(history, 'bronkhorst_temperature_c', offline);

  const pump = instruments?.pump, meter = instruments?.flow;
  const motor = state.value === null ? '—' : STATES[state.value] ?? '—';
  const setText = pump?.details?.['Infuse rate set'];
  const [setValue, setUnit] = set.value !== null && setText ? [setText.split(' ')[0], setText.split(' ').slice(1).join(' ')] : [compact(set.value), 'µL/min'];

  const times = history?.points.map((p) => p.t) ?? [];
  const to = history?.now ?? 0;
  const from = savedId ? times[0] ?? to : to - seconds;
  const breaks = timeBreaks(times);
  const collected = (ch: string) => history?.points.map((p) => p.c?.[ch] ?? null) ?? [];
  const reads = cursor === null ? null : {
    rate: readAt(times, series(history, RATE), collected(RATE), cursor, breaks),
    flow: readAt(times, series(history, FLOW), collected(FLOW), cursor, breaks),
  };

  return (
    <Stack gap="md" data-testid="lab-hydrodynamics">
      <PageHead title="Hydrodynamics" subtitle="Water injection, independent mass flow and CO₂ pump readback." action="Open Master Control" page="master"
        seconds={seconds} onSeconds={setSeconds} savedId={savedId} offline={offline} finishedId={finishedId} showView={showView} />
      <RecordedBy recorded={recorded} savedId={savedId} />
      <LinkedMoment at={at} from={from} to={to} />
      <SimpleGrid cols={{ base: 2, md: 4 }}>
        <Stat id="lab-rate" label="Harvard current rate" value={compact(rate.value)} unit="µL/min" note={rate.note ?? `Pump-reported · ${motor}`} />
        <Stat id="lab-rate-set" label="Harvard infuse rate set" value={setValue} unit={setUnit} note={set.note ?? 'Configured rate readback'} />
        <Stat id="lab-flow" label="Bronkhorst mass flow" value={signed(flow.value, 3)} unit="g/h" note={flow.note ?? 'Measured · Signed value'} />
        <Stat id="lab-isco" label="ISCO CO₂ pump pressure" value="—" note="Readback unavailable" />
      </SimpleGrid>
      <Card withBorder radius="md" p="sm" data-testid="hydro-cursor">
        <Group justify="space-between" mb={4}>
          <Group gap="xs">
            <Text size="sm" fw={600}>Time cursor</Text>
            {cursor === null ? <Text size="sm" c="dimmed">Hover either chart to read both instruments at one time; click to pin.</Text> : (
              <>
                <Text size="sm" data-testid="hydro-cursor-time">{tenth(cursor)}{savedId && times.length ? ` · +${(cursor - times[0]).toFixed(1)} s into the run` : ''}</Text>
                {pinned !== null && hover === null && <Badge size="xs" variant="light">Pinned</Badge>}
              </>
            )}
          </Group>
          {pinned !== null && <Button size="compact-xs" variant="subtle" onClick={() => setPinned(null)} data-testid="hydro-cursor-clear">Clear</Button>}
        </Group>
        <Table fz="sm" withRowBorders={false}>
            <Table.Thead><Table.Tr><Table.Th>Channel</Table.Th><Table.Th>Reading at cursor</Table.Th><Table.Th>Instrument read at</Table.Th><Table.Th>Sample frame</Table.Th></Table.Tr></Table.Thead>
            <Table.Tbody>
              <CursorRow name="Harvard current rate" unit="µL/min" read={reads?.rate ?? null} digits={3} testId="hydro-cursor-rate" />
              <CursorRow name="Bronkhorst mass flow" unit="g/h" read={reads?.flow ?? null} digits={3} testId="hydro-cursor-flow" />
            </Table.Tbody>
        </Table>
      </Card>
      <Grid>
        <Grid.Col span={{ base: 12, md: 8 }}>
          <Card withBorder radius="md" p="md" h="100%">
            <Title order={4} mb="xs">Harvard water injection rate · µL/min</Title>
            <LabChart testId="lab-chart-rate" times={times} from={from} to={to} marker={at} cursor={cursor} onCursor={onCursor}
              series={[{ label: 'Pump-reported current rate', color: '#1c7ed6', values: series(history, 'pump_rate_h2o_ul_min') }]} />
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 4 }}>
          <DeviceCard title="Harvard PHD ULTRA" instrument={pump} stale={state.state !== 'ok'} linkText="Open Syringe Pump" page="pump" recorded={!!savedId}
            rows={[['Motor state', motor], ['Delivered volume', volume.value === null ? '—' : `${compact(volume.value)} µL`], ['Target time', pump?.details?.['Target time'] ?? '—']]} />
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 8 }}>
          <Card withBorder radius="md" p="md" h="100%">
            <Title order={4} mb="xs">Bronkhorst measured mass flow · g/h</Title>
            <LabChart testId="lab-chart-flow" times={times} from={from} to={to} marker={at} cursor={cursor} onCursor={onCursor}
              series={[{ label: 'Measured mass flow', color: '#0f766e', values: series(history, 'bronkhorst_water_mass_flow') }]} />
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 4 }}>
          <DeviceCard title="Bronkhorst mini CORI-FLOW" instrument={meter} stale={meterT.state !== 'ok'} linkText="Open Flow Meter" page="flow" recorded={!!savedId}
            rows={[['Configured fluid', meter?.details?.Fluid ?? '—'], ['Meter temperature', meterT.value === null ? '—' : `${meterT.value.toFixed(2)} °C`], ['Reported setpoint source', meter?.details?.['Setpoint source'] ?? '—']]} />
        </Grid.Col>
      </Grid>
    </Stack>
  );
}
