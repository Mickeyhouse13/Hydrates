/** Hydrodynamics page — Taylor flow, restriction indicator. */
import { useEffect, useState } from 'react';
import { Stack, Title, Grid, Card, Text, Badge, Group, Button, Code, NumberInput } from '@mantine/core';
import { TimeChart } from '../components/TimeChart';
import type { Series } from '../components/TimeChart';
import { get } from '../utils/api';
import type { TelemetryFrame } from '../types';

const GAS_SERIES: Series[] = [
  { label: 'Methane flow', unit: 'sccm', color: '#f08c00', channel: 'q_ch4_sccm' },
];
const WATER_SERIES: Series[] = [
  { label: 'Water flow', unit: 'µL/min', color: '#1c7ed6', channel: 'q_h2o_ul_min' },
];
const DP_SERIES: Series[] = [
  { label: 'Estimated dP', unit: 'mbar', color: '#ae3ec9', channel: 'dp_mbar' },
];

interface HydroResult {
  u_mm_s?: number;
  beta?: number;
  regime: string;
  model: boolean;
  basis?: string;
}
interface RestrictionResult {
  dp_ratio_vs_model: number;
  level: string;
  note?: string;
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
      const r = await get<{ hydro: HydroResult }>(`/api/analysis/hydro?q_g_ul_min=${qg}&q_l_ul_min=${ql}`);
      setHydro(r.hydro);
    } catch { /* ignore */ }
  };

  const fetchRestriction = async () => {
    try {
      const r = await get<{ restriction?: RestrictionResult }>('/api/analysis/restriction');
      setRestriction(r.restriction ?? null);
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
            <TimeChart frames={frames} series={GAS_SERIES} title="Methane (sccm)" />
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder p="sm">
            <TimeChart frames={frames} series={WATER_SERIES} title="Water (µL/min)" />
          </Card>
        </Grid.Col>
      </Grid>

      <Card withBorder p="sm">
        <TimeChart frames={frames} series={DP_SERIES} title="Estimated differential pressure (mbar) — absolute sensor subtraction, not a plugging detector" />
      </Card>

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
                <Text size="sm">Model flow velocity: {hydro.u_mm_s?.toFixed(2) ?? "—"} mm/s</Text>
                <Text size="sm">Model gas fraction: {hydro.beta?.toFixed(3) ?? "—"}</Text>
                <Text size="sm">Flow regime: <Badge size="sm">{hydro.regime}</Badge></Text>
                <Text size="xs" c="dimmed">Model only; not experimentally validated</Text>
                {hydro.basis && <Code block>{hydro.basis}</Code>}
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
                    color="gray"
                  >
                    {restriction.level}
                  </Badge>
                </Group>
                <Text size="sm">dP ratio: {Number.isFinite(restriction.dp_ratio_vs_model) ? restriction.dp_ratio_vs_model.toFixed(3) : "not available"}</Text>
                <Text size="xs" c="dimmed">Unvalidated estimate. Never use for pressure or shutoff decisions.</Text>
                {restriction.note && <Code block>{restriction.note}</Code>}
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
