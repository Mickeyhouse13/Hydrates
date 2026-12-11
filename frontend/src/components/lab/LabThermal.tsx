/** Thermal & Pressure fed by Lab Controller. Cold-block temperature (MP-2444), setpoint, output and alarms stay separate;
 * the cold block is not called rail temperature, and reactor pressure is unavailable until a verified source is connected. */
import { Alert, Anchor, Card, Grid, SimpleGrid, Stack, Text, Title } from '@mantine/core';
import { useNavigate } from 'react-router-dom';
import { COLD_BLOCK_LABEL, COLD_BLOCK_SHORT } from '../../constants/channels';
import type { LabRun } from '../../types/runControl';
import { clock, readout, series, useLabData, useLabWindow } from './data';
import { LabChart } from './LabChart';
import { DeviceCard, LinkedMoment, NotConnectedList, PageHead, RecordedBy, Stat, ThermalTabs } from './parts';

const temp = (v: number | null) => (v === null ? '—' : v.toFixed(2).replace('-', '−'));

export function LabThermal({ run }: { run: LabRun | null }) {
  const [seconds, setSeconds] = useLabWindow();
  const { history, instruments, savedId, offline, finishedId, showView, at, recorded } = useLabData(seconds, run);
  const nav = useNavigate();
  const control = readout(history, 'te_control_temp_c', offline);
  const setpoint = readout(history, 'te_setpoint_c', offline);
  const power = readout(history, 'te_output_power_pct', offline);
  const output = readout(history, 'te_output_on', offline);

  const te = instruments?.temperature;
  // In a saved run the instrument is the one captured with the run; its alarm text then is history, so only live shows it.
  const alarms = !savedId && te?.details?.Alarms && te.details.Alarms !== 'none' ? te.details.Alarms : null;
  const outputText = output.value === null ? '—' : output.value ? 'On' : 'Off';
  const times = history?.points.map((p) => p.t) ?? [];
  const to = history?.now ?? 0;
  const from = savedId ? times[0] ?? to : to - seconds;

  return (
    <Stack gap="md" data-testid="lab-thermal">
      <PageHead title="Thermal & Pressure" subtitle="Temperature, setpoint, alarms and reactor pressure on the run time axis." action="Temperature Controller" page="temperature"
        seconds={seconds} onSeconds={setSeconds} savedId={savedId} offline={offline} finishedId={finishedId} showView={showView} />
      <ThermalTabs active="thermal" />
      <RecordedBy recorded={recorded} savedId={savedId} />
      <LinkedMoment at={at} from={from} to={to} />
      <SimpleGrid cols={{ base: 2, md: 4 }}>
        <Stat id="lab-control-temp" label={COLD_BLOCK_LABEL} value={temp(control.value)} unit="°C" note={control.note ?? ['TC-36-25', te?.port].filter(Boolean).join(' · ')} />
        <Stat id="lab-setpoint" label="Controller setpoint" value={temp(setpoint.value)} unit="°C" note={setpoint.note ?? 'TE setpoint readback'} />
        <Stat id="lab-output" label="TEC output" value={power.value === null ? '—' : String(Math.round(power.value))} unit="%" note={power.note ?? `Controller reports output ${outputText.toLowerCase()}`} />
        <Stat id="lab-reactor-pressure" label="Reactor pressure" value="—" note="DAQ source unverified" />
      </SimpleGrid>
      <Grid>
        <Grid.Col span={{ base: 12, md: 8 }}>
          <Card withBorder radius="md" p="md" h="100%">
            <Title order={4} mb="xs">Temperature and controller setpoint · °C</Title>
            <LabChart testId="lab-chart-temperature" times={times} from={from} to={to} marker={at} series={[
              { label: COLD_BLOCK_SHORT, color: '#1c7ed6', values: series(history, 'te_control_temp_c') },
              { label: 'Controller setpoint', color: '#7048a8', dashed: true, values: series(history, 'te_setpoint_c') },
            ]} />
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 4 }}>
          <DeviceCard title="TE Technology TC-36-25" instrument={te} stale={setpoint.state !== 'ok'} linkText="Open Temperature Controller" page="temperature" recorded={!!savedId}
            rows={[['Output state', outputText], ['Setpoint source', te?.details?.['Setpoint source'] ?? '—'], ['Control type', te?.details?.['Control type'] ?? '—'], ['Last valid sample', clock(control.collected)]]}>
            {alarms && (
              <Alert color="yellow" variant="light" mb="sm" title={alarms.charAt(0).toUpperCase() + alarms.slice(1)} data-testid="lab-alarm">
                {alarms.includes('open sensor 1') ? 'Cold-block (MP-2444) reading withheld while this alarm is active.'
                  : alarms.includes('open sensor 2') ? 'Sensor 2 reading withheld while this alarm is active.' : 'The controller reports this alarm.'}
              </Alert>
            )}
          </DeviceCard>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 8 }}>
          <Card withBorder radius="md" p="md" h="100%">
            <Title order={4} mb="xs">Reactor pressure</Title>
            <Card withBorder bg="gray.0" ta="center" py="xl" data-testid="lab-pressure-unavailable">
              <Text fw={600}>Reactor pressure unavailable</Text>
              <Text size="sm" c="dimmed">Upstream and downstream traces appear when the DAQ is verified.</Text>
            </Card>
            <Title order={5} mt="md" mb="xs">Not connected</Title>
            <NotConnectedList testId="thermal-unavailable-list" />
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 4 }}>
          <Card withBorder radius="md" p="md" h="100%">
            <Title order={4} mb="xs">Run events</Title>
            <Text c="dimmed" size="sm" mb="sm">{run ? `${run.name} · ${run.status.replace('_', ' ')}` : 'No run selected'}</Text>
            <Anchor size="sm" fw={600} component="button" ta="left" onClick={() => nav(run ? `/experiments/${run.run_id}` : '/experiments')}>Open Experimental Portal →</Anchor>
          </Card>
        </Grid.Col>
      </Grid>
    </Stack>
  );
}
