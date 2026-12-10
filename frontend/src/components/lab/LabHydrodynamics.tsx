/** Hydrodynamics fed by Lab Controller. The configured rate, the pump-reported current rate and the measured mass flow
 * are three different quantities and are never merged. */
import { Card, Grid, SimpleGrid, Stack, Title } from '@mantine/core';
import type { LabRun } from '../../types/runControl';
import { readout, series, useLabData, useLabWindow } from './data';
import { LabChart } from './LabChart';
import { DeviceCard, LinkedMoment, PageHead, Stat } from './parts';

const signed = (v: number | null, digits: number) => (v === null ? '—' : v.toFixed(digits).replace('-', '−'));
const compact = (v: number | null) => (v === null ? '—' : String(+v.toFixed(3)).replace('-', '−'));
const STATES = ['Idle', 'Infusing', 'Withdrawing', 'Stalled'];

export function LabHydrodynamics({ run }: { run: LabRun | null }) {
  const [seconds, setSeconds] = useLabWindow();
  const { history, instruments, savedId, offline, finishedId, showView, at } = useLabData(seconds, run);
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

  return (
    <Stack gap="md" data-testid="lab-hydrodynamics">
      <PageHead title="Hydrodynamics" subtitle="Water injection, independent mass flow and CO₂ pump readback." action="Open Master Control" page="master"
        seconds={seconds} onSeconds={setSeconds} savedId={savedId} offline={offline} finishedId={finishedId} showView={showView} />
      <LinkedMoment at={at} from={from} to={to} />
      <SimpleGrid cols={{ base: 2, md: 4 }}>
        <Stat id="lab-rate" label="Harvard current rate" value={compact(rate.value)} unit="µL/min" note={rate.note ?? `Pump-reported · ${motor}`} />
        <Stat id="lab-rate-set" label="Harvard infuse rate set" value={setValue} unit={setUnit} note={set.note ?? 'Configured rate readback'} />
        <Stat id="lab-flow" label="Bronkhorst mass flow" value={signed(flow.value, 3)} unit="g/h" note={flow.note ?? 'Measured · Signed value'} />
        <Stat id="lab-isco" label="ISCO CO₂ pump pressure" value="—" note="Readback unavailable" />
      </SimpleGrid>
      <Grid>
        <Grid.Col span={{ base: 12, md: 8 }}>
          <Card withBorder radius="md" p="md" h="100%">
            <Title order={4} mb="xs">Harvard water injection rate · µL/min</Title>
            <LabChart testId="lab-chart-rate" times={times} from={from} to={to} marker={at}
              series={[{ label: 'Pump-reported current rate', color: '#1c7ed6', values: series(history, 'pump_rate_h2o_ul_min') }]} />
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 4 }}>
          <DeviceCard title="Harvard PHD ULTRA" instrument={pump} stale={state.state !== 'ok'} linkText="Open Syringe Pump" page="pump"
            rows={[['Motor state', motor], ['Delivered volume', volume.value === null ? '—' : `${compact(volume.value)} µL`], ['Target time', pump?.details?.['Target time'] ?? '—']]} />
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 8 }}>
          <Card withBorder radius="md" p="md" h="100%">
            <Title order={4} mb="xs">Bronkhorst measured mass flow · g/h</Title>
            <LabChart testId="lab-chart-flow" times={times} from={from} to={to} marker={at}
              series={[{ label: 'Measured mass flow', color: '#0f766e', values: series(history, 'bronkhorst_water_mass_flow') }]} />
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 4 }}>
          <DeviceCard title="Bronkhorst mini CORI-FLOW" instrument={meter} stale={meterT.state !== 'ok'} linkText="Open Flow Meter" page="flow"
            rows={[['Configured fluid', meter?.details?.Fluid ?? '—'], ['Meter temperature', meterT.value === null ? '—' : `${meterT.value.toFixed(2)} °C`], ['Reported setpoint source', meter?.details?.['Setpoint source'] ?? '—']]} />
        </Grid.Col>
      </Grid>
    </Stack>
  );
}
