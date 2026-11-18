/** Hydrodynamics page — Taylor flow, restriction indicator. */
import { useEffect, useState } from 'react';
import { Stack, Title, Grid, Card, Text, Badge, Group, Button, Code, NumberInput } from '@mantine/core';
import { TimeChart } from '../components/TimeChart';
import type { Series } from '../components/TimeChart';
import { get } from '../utils/api';
import type { TelemetryFrame } from '../types';

const FLOW_SERIES: Series[] = [
  { label: 'Gas flow', unit: 'µL/min', color: '#f08c00', channel: 'q_g_uL_min' },
  { label: 'Liquid flow', unit: 'µL/min', color: '#1c7ed6', channel: 'q_l_uL_min' },
];
const DP_SERIES: Series[] = [
  { label: 'dP', unit: 'mbar', color: '#ae3ec9', channel: 'dP_mbar' },
];

interface HydroResult {
  slug_vel_mm_s: number;
  void_fraction: number;
  flow_regime: string;
  kind: string;
  limitations?: string[];
}

interface RestrictionResult {
  indicator: number;
  dp_ratio: number;
  kind: string;
  limitations?: string[];
}

interface Props {
  frames: TelemetryFrame[];
}

export function Hydrodynamics({ frames }: Props) {
  const [hydro, setHydro] = useState<HydroResult | null>(null);
  const [restriction, setRestriction] = useState<RestrictionResult | null>(null);
  const [qg, setQg] = useState<number>(1.84);
  const [ql, setQl] = useState<number>(1.0);

  const fetchHydro = async () => {
    try {
      const r = await get<HydroResult>(`/api/analysis/hydro?q_g_ul_min=${qg}&q_l_ul_min=${ql}`);
      setHydro(r);
    } catch { /* ignore */ }
  };

  const fetchRestriction = async () => {
    try {
      const r = await get<RestrictionResult>('/api/analysis/restriction');
      setRestriction(r);
    } catch { /* ignore */ }
  };

  useEffect(() => {
    fetchHydro();
    fetchRestriction();
  }, []);

  return (
    <Stack gap="md">
      <Title order={3}>Hydrodynamics</Title>

      {/* Flow rates chart */}
      <Grid>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder p="sm">
            <TimeChart frames={frames} series={FLOW_SERIES} title="Flow Rates" />
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder p="sm">
            <TimeChart frames={frames} series={DP_SERIES} title="Differential Pressure" />
          </Card>
        </Grid.Col>
      </Grid>

      {/* Taylor flow analysis */}
      <Grid>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder p="sm">
            <Title order={5} mb="sm">Taylor Flow Analysis</Title>
            <Group mb="sm">
              <NumberInput label="q_g (µL/min)" value={qg} onChange={(v) => setQg(Number(v))} w={120} size="xs" />
              <NumberInput label="q_l (µL/min)" value={ql} onChange={(v) => setQl(Number(v))} w={120} size="xs" />
              <Button onClick={fetchHydro} mt={22} size="xs">Calculate</Button>
            </Group>
            {hydro && (
              <Stack gap="xs">
                <Text size="sm">Slug velocity: {hydro.slug_vel_mm_s.toFixed(2)} mm/s</Text>
                <Text size="sm">Void fraction: {hydro.void_fraction.toFixed(3)}</Text>
                <Text size="sm">Flow regime: <Badge size="sm">{hydro.flow_regime}</Badge></Text>
                <Text size="xs" c="dimmed">Kind: {hydro.kind}</Text>
                {hydro.limitations && hydro.limitations.length > 0 && (
                  <Code block>{hydro.limitations.join('\n')}</Code>
                )}
              </Stack>
            )}
          </Card>
        </Grid.Col>

        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder p="sm">
            <Title order={5} mb="sm">Restriction Indicator</Title>
            <Button onClick={fetchRestriction} size="xs" mb="sm">Refresh</Button>
            {restriction && (
              <Stack gap="xs">
                <Group>
                  <Text size="sm">Indicator:</Text>
                  <Badge
                    size="lg"
                    color={restriction.indicator < 0.5 ? 'green' : restriction.indicator < 0.8 ? 'yellow' : 'red'}
                  >
                    {restriction.indicator.toFixed(2)}
                  </Badge>
                </Group>
                <Text size="sm">dP ratio: {restriction.dp_ratio.toFixed(3)}</Text>
                <Text size="xs" c="dimmed">Kind: {restriction.kind}</Text>
                {restriction.limitations && restriction.limitations.length > 0 && (
                  <Code block>{restriction.limitations.join('\n')}</Code>
                )}
              </Stack>
            )}

            <Card withBorder mt="sm" p="xs" bg="yellow.0">
              <Text size="xs" fw={600} c="yellow.9">⚠ Plugging Prediction</Text>
              <Text size="xs" c="dimmed">
                Plugging prediction is not available. The model requires
                validation against experimental data before it can be
                used for real-time prediction. This status is intentional.
              </Text>
            </Card>
          </Card>
        </Grid.Col>
      </Grid>
    </Stack>
  );
}
