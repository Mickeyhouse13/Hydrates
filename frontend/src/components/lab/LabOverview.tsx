/** Overview card for the Lab Controller source: every channel it supplies, live once a second, with a short trend.
 * Rail temperature and reactor pressure are not among them; the cold block (MP-2444) is never shown as rail temperature. */
import { Card, Grid, Group, SimpleGrid, Text, Title } from '@mantine/core';
import { COLD_BLOCK_LABEL, COLD_BLOCK_NOTE, COLD_BLOCK_SHORT } from '../../constants/channels';
import { readout, series, useLabData } from './data';
import { LabChart } from './LabChart';
import { Stat } from './parts';

const WINDOW_S = 300;
const fixed = (v: number | null, digits: number) => (v === null ? '—' : v.toFixed(digits).replace('-', '−'));
const compact = (v: number | null) => (v === null ? '—' : String(+v.toFixed(3)).replace('-', '−'));
const PUMP_STATES = ['Idle', 'Infusing', 'Withdrawing', 'Stalled'];

export function LabOverview() {
  const { history, instruments, offline } = useLabData(WINDOW_S, null); // always live: Overview never shows a saved run here
  const cold = readout(history, 'te_control_temp_c', offline);
  const setpoint = readout(history, 'te_setpoint_c', offline);
  const power = readout(history, 'te_output_power_pct', offline);
  const rate = readout(history, 'pump_rate_h2o_ul_min', offline);
  const volume = readout(history, 'pump_volume_ul', offline);
  const state = readout(history, 'pump_state_code', offline);
  const flow = readout(history, 'bronkhorst_water_mass_flow', offline);
  const meterT = readout(history, 'bronkhorst_temperature_c', offline);
  const motor = state.value === null ? null : PUMP_STATES[state.value] ?? null;
  const live = (['temperature', 'pump', 'flow'] as const).filter((k) => instruments?.[k]?.connected);
  const connected = live.length;
  const simulated = live.filter((k) => instruments?.[k]?.simulated).length;

  const times = history?.points.map((p) => p.t) ?? [];
  const to = history?.now ?? 0;

  return (
    <Card withBorder p="sm" data-testid="lab-overview" data-offline={offline ? 'true' : 'false'}>
      <Group justify="space-between" mb="xs">
        <Title order={5}>Lab Controller · live</Title>
        <Text size="xs" c="dimmed" data-testid="lab-overview-connected">
          {offline ? 'Web app not reachable' : `${connected} of 3 instruments connected${simulated ? ` (${simulated} simulated)` : ''}`} · updates every second
        </Text>
      </Group>
      <SimpleGrid cols={{ base: 2, md: 4 }} mb="sm">
        <Stat id="lab-ov-cold" label={COLD_BLOCK_LABEL} value={fixed(cold.value, 2)} unit="°C" note={cold.note ?? `Setpoint ${fixed(setpoint.value, 2)} °C`} />
        <Stat id="lab-ov-power" label="TEC output" value={power.value === null ? '—' : String(Math.round(power.value))} unit="%" note={power.note ?? 'Controller readback'} />
        <Stat id="lab-ov-rate" label="Harvard current rate" value={compact(rate.value)} unit="µL/min"
          note={rate.note ?? `${motor ?? '—'} · delivered ${compact(volume.value)} µL`} />
        <Stat id="lab-ov-flow" label="Bronkhorst mass flow" value={fixed(flow.value, 3)} unit="g/h" note={flow.note ?? `Meter ${fixed(meterT.value, 2)} °C`} />
      </SimpleGrid>
      <Grid>
        <Grid.Col span={{ base: 12, md: 4 }}>
          <Text size="sm" fw={600}>Cold block and setpoint · °C · last 5 min</Text>
          <LabChart testId="lab-ov-chart-temperature" times={times} from={to - WINDOW_S} to={to} series={[
            { label: COLD_BLOCK_SHORT, color: '#1c7ed6', values: series(history, 'te_control_temp_c') },
            { label: 'Setpoint', color: '#7048a8', dashed: true, values: series(history, 'te_setpoint_c') },
          ]} />
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 4 }}>
          <Text size="sm" fw={600}>Harvard current rate · µL/min · last 5 min</Text>
          <LabChart testId="lab-ov-chart-rate" times={times} from={to - WINDOW_S} to={to}
            series={[{ label: 'Pump-reported rate', color: '#e8590c', values: series(history, 'pump_rate_h2o_ul_min') }]} />
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 4 }}>
          <Text size="sm" fw={600}>Bronkhorst mass flow · g/h · last 5 min</Text>
          <LabChart testId="lab-ov-chart-flow" times={times} from={to - WINDOW_S} to={to}
            series={[{ label: 'Measured mass flow', color: '#0f766e', values: series(history, 'bronkhorst_water_mass_flow') }]} />
        </Grid.Col>
      </Grid>
      <Text size="xs" c="dimmed" mt="xs">
        {COLD_BLOCK_NOTE} No reactor pressure is connected, so equilibrium, subcooling and P–T comparisons stay unavailable.
      </Text>
    </Card>
  );
}
