/** Hydrate Growth page — equilibrium, induction, subcooling. */
import { useEffect, useState } from 'react';
import { Stack, Title, Grid, Card, Text, Group, Badge, Code, NumberInput, Button } from '@mantine/core';
import { TimeChart } from '../components/TimeChart';
import type { Series } from '../components/TimeChart';
import { SampleDisplay } from '../components/SampleDisplay';
import { get } from '../utils/api';
import type { TelemetryFrame, Sample } from '../types';

const SUB_SERIES: Series[] = [
  { label: 'T rail', unit: '°C', color: '#e03131', channel: 'T_rail_C' },
  { label: 'T eq (calc)', unit: '°C', color: '#1c7ed6', channel: 'T_eq_C' },
];

interface EqResult {
  T_eq_C: number;
  p_bar: number;
  kind: string;
  limitations?: string[];
}

interface FluidResult {
  T_fluid_C: number;
  sigma: number;
  kind: string;
}

interface Props {
  frames: TelemetryFrame[];
}

export function HydrateGrowth({ frames }: Props) {
  const [eq, setEq] = useState<EqResult | null>(null);
  const [fluid, setFluid] = useState<FluidResult | null>(null);
  const [pressure, setPressure] = useState<number>(80);
  const latest = frames.length > 0 ? frames[frames.length - 1] : null;

  const fetchEq = async () => {
    try {
      const r = await get<EqResult>(`/api/analysis/equilibrium?p_bar=${pressure}`);
      setEq(r);
    } catch { /* ignore */ }
  };

  const fetchFluid = async () => {
    if (!latest) return;
    const tRail = latest.values['T_rail_C']?.value;
    if (tRail == null) return;
    try {
      const r = await get<FluidResult>(`/api/analysis/fluid_temperature?t_rail_c=${tRail}`);
      setFluid(r);
    } catch { /* ignore */ }
  };

  useEffect(() => {
    fetchEq();
  }, []);

  useEffect(() => {
    fetchFluid();
  }, [latest?.t_s]);

  const tRailSample = latest?.values['T_rail_C'] ?? null;
  const tRail = tRailSample?.value ?? null;
  const subcooling = eq && tRail != null ? eq.T_eq_C - tRail : null;

  // Build a synthetic sample for equilibrium display
  const eqSample: Sample | null = eq ? {
    t_s: latest?.t_s ?? 0, channel: 'T_eq_C', value: eq.T_eq_C,
    kind: eq.kind as any, quality: 'ok', source: 'equilibrium_calc',
  } : null;

  const fluidSample: Sample | null = fluid ? {
    t_s: latest?.t_s ?? 0, channel: 'T_fluid_C', value: fluid.T_fluid_C,
    kind: 'estimated', quality: 'ok', source: 'fluid_estimate',
  } : null;

  return (
    <Stack gap="md">
      <Title order={3}>Hydrate Growth</Title>

      {/* Key indicators */}
      <Grid>
        <Grid.Col span={{ base: 6, sm: 3 }}>
          <SampleDisplay sample={tRailSample} label="T rail" />
        </Grid.Col>
        <Grid.Col span={{ base: 6, sm: 3 }}>
          <SampleDisplay sample={eqSample} label="T equilibrium" />
        </Grid.Col>
        <Grid.Col span={{ base: 6, sm: 3 }}>
          <Card withBorder p="sm" ta="center">
            <Text size="xs" c="dimmed">Subcooling</Text>
            <Text size="xl" fw={700} c={subcooling != null && subcooling > 0 ? 'cyan' : 'gray'}>
              {subcooling != null ? `${subcooling.toFixed(1)} °C` : '—'}
            </Text>
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 6, sm: 3 }}>
          <SampleDisplay sample={fluidSample} label="T fluid (est)" />
        </Grid.Col>
      </Grid>

      {/* Temperature chart */}
      <Card withBorder p="sm">
        <TimeChart frames={frames} series={SUB_SERIES} title="Temperature vs Equilibrium" />
      </Card>

      {/* Equilibrium calculator */}
      <Grid>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder p="sm">
            <Title order={5} mb="sm">Equilibrium Calculator</Title>
            <Group mb="sm">
              <NumberInput label="Pressure (bar)" value={pressure} onChange={(v) => setPressure(Number(v))} w={140} size="xs" />
              <Button onClick={fetchEq} mt={22} size="xs">Calculate</Button>
            </Group>
            {eq && (
              <Stack gap="xs">
                <Text size="sm">T_eq = {eq.T_eq_C.toFixed(2)} °C at {eq.p_bar} bar</Text>
                <Text size="xs" c="dimmed">Kind: {eq.kind}</Text>
                {eq.limitations && eq.limitations.length > 0 && (
                  <Code block>{eq.limitations.join('\n')}</Code>
                )}
              </Stack>
            )}
          </Card>
        </Grid.Col>

        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder p="sm">
            <Title order={5} mb="xs">Growth State</Title>
            <Text size="sm">
              Hydrate formation requires subcooling (T_rail &lt; T_eq).
              The subcooling drives the thermodynamic force for
              nucleation and growth. Induction time depends on
              subcooling magnitude, gas composition, and capillary geometry.
            </Text>
            {subcooling != null && (
              <Badge mt="sm" size="lg" color={subcooling > 2 ? 'cyan' : subcooling > 0 ? 'blue' : 'gray'}>
                {subcooling > 2 ? 'Strong subcooling — hydrate likely' :
                 subcooling > 0 ? 'Mild subcooling' :
                 'Above equilibrium — no hydrate expected'}
              </Badge>
            )}
          </Card>
        </Grid.Col>
      </Grid>
    </Stack>
  );
}
