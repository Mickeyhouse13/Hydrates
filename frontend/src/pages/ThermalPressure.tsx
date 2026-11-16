/** Thermal & Pressure monitoring page. */
import { Stack, Title, Grid, Card, Text, Alert } from '@mantine/core';
import { IconAlertTriangle } from '@tabler/icons-react';
import { TimeChart } from '../components/TimeChart';
import type { Series } from '../components/TimeChart';
import { SampleDisplay } from '../components/SampleDisplay';
import type { TelemetryFrame } from '../types';

const TEMP_SERIES: Series[] = [
  { label: 'T rail', unit: '°C', color: '#e03131', channel: 'T_rail_C' },
  { label: 'T ambient', unit: '°C', color: '#868e96', channel: 'T_ambient_C' },
];
const PRESSURE_SERIES: Series[] = [
  { label: 'P upstream', unit: 'bar', color: '#f08c00', channel: 'p_up_bar' },
  { label: 'dP', unit: 'mbar', color: '#ae3ec9', channel: 'dP_mbar' },
];

interface Props {
  frames: TelemetryFrame[];
}

export function ThermalPressure({ frames }: Props) {
  const latest = frames.length > 0 ? frames[frames.length - 1] : null;

  return (
    <Stack gap="md">
      <Title order={3}>Thermal & Pressure</Title>

      <Alert icon={<IconAlertTriangle size={16} />} color="orange" variant="light">
        <Text size="sm" fw={600}>Safety: Monitoring only</Text>
        <Text size="xs">
          This dashboard does not control temperature or pressure.
          The TEC controller (TE Tech TC-720) and back-pressure regulator
          operate independently. Pressure limits and assembly qualification
          are unresolved — treat displayed pressures as reference only.
          Hardware interlocks are independent of this web application.
        </Text>
      </Alert>

      {/* Key values */}
      <Grid>
        {[
          { ch: 'T_rail_C', label: 'T rail' },
          { ch: 'T_ambient_C', label: 'T ambient' },
          { ch: 'p_up_bar', label: 'P upstream' },
          { ch: 'dP_mbar', label: 'dP' },
        ].map(({ ch, label }) => {
          const sample = latest?.values[ch] ?? null;
          return (
            <Grid.Col key={ch} span={{ base: 6, sm: 3 }}>
              <SampleDisplay sample={sample} label={label} />
            </Grid.Col>
          );
        })}
      </Grid>

      {/* Charts */}
      <Grid>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder p="sm">
            <TimeChart frames={frames} series={TEMP_SERIES} title="Temperatures" height={300} />
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder p="sm">
            <TimeChart frames={frames} series={PRESSURE_SERIES} title="Pressures" height={300} />
          </Card>
        </Grid.Col>
      </Grid>

      <Card withBorder p="sm">
        <Title order={5} mb="xs">Pressure Reference</Title>
        <Text size="xs" c="dimmed">
          p_up_bar is reported as absolute pressure (gauge + atmospheric).
          The pressure reference convention is set in the channel definitions.
          dP_mbar is differential pressure across the capillary, measured
          by an independent differential pressure transducer.
        </Text>
      </Card>
    </Stack>
  );
}
