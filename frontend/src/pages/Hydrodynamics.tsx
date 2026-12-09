/** Hydrodynamics page — Taylor flow, restriction indicator. */
import { useEffect, useState, type ReactNode } from 'react';
import { Stack, Title, Grid, Card, Text, Badge, Group, Button, Code, NumberInput } from '@mantine/core';
import { TimeChart } from '../components/TimeChart';
import type { Series } from '../components/TimeChart';
import { get } from '../utils/api';
import { FlowRegimePanel } from '../components/FlowRegimePanel';
import { PumpMonitorCard } from '../components/PumpMonitorCard';
import { BronkhorstCard, Co2PumpCard } from '../components/Co2AndFlowCards';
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
interface RestrictionResponse {
  available: boolean;
  restriction: RestrictionResult | null;
  reason?: string;
}

interface Props {
  frames: TelemetryFrame[];
  runKey?: string | null;
  /** Lab Controller readouts; they replace the generic instrument cards and charts. */
  lab?: ReactNode;
}

const INITIAL_QG = 1.84;
const INITIAL_QL = 1.0;

async function requestHydro(qg: number, ql: number): Promise<HydroResult | null> {
  try { return (await get<{ hydro: HydroResult }>(`/api/analysis/hydro?q_g_ul_min=${qg}&q_l_ul_min=${ql}`)).hydro; } catch { return null; }
}
async function requestRestriction(): Promise<RestrictionResponse | null> {
  try { return await get<RestrictionResponse>('/api/analysis/restriction'); } catch { return null; }
}

export function Hydrodynamics({ frames, runKey = null, lab = null }: Props) {
  const [hydro, setHydro] = useState<HydroResult | null>(null);
  const [restriction, setRestriction] = useState<RestrictionResponse | null>(null);
  const [qg, setQg] = useState<number>(INITIAL_QG);
  const [ql, setQl] = useState<number>(INITIAL_QL);

  const fetchHydro = async () => {
    const r = await requestHydro(qg, ql);
    if (r) setHydro(r);
  };

  const fetchRestriction = async () => {
    const r = await requestRestriction();
    if (r) setRestriction(r);
  };

  // Loaded once when the page opens (with the initial flow rates); afterwards only the buttons request again.
  useEffect(() => {
    let alive = true;
    void requestHydro(INITIAL_QG, INITIAL_QL).then((r) => { if (alive && r) setHydro(r); });
    void requestRestriction().then((r) => { if (alive && r) setRestriction(r); });
    return () => { alive = false; };
  }, []);

  return (
    <Stack gap="md">
      {lab ? <>{lab}<Title order={4}>Flow analysis and CO₂ readback</Title><Co2PumpCard frame={frames.length ? frames[frames.length - 1] : null} /></> : <>
      <Title order={3}>Hydrodynamics</Title>
      <PumpMonitorCard frame={frames.length ? frames[frames.length - 1] : null} />
      <Co2PumpCard frame={frames.length ? frames[frames.length - 1] : null} />
      <BronkhorstCard frame={frames.length ? frames[frames.length - 1] : null} />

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
      </>}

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
                <Badge color="orange" size="sm">
                  {restriction.available ? 'Research-only estimate' : 'Unavailable — unvalidated sensor resolution'}
                </Badge>
                <Text size="sm">{restriction.reason ?? 'No validated restriction measurement available.'}</Text>
                {restriction.available && restriction.restriction && (
                  <Text size="xs" c="dimmed">Model/measurement ratio: {restriction.restriction.dp_ratio_vs_model.toFixed(3)} (NOT an interlock)</Text>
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
      <FlowRegimePanel runKey={runKey} modelPrediction={hydro ? { regime: hydro.regime, basis: `Taylor-flow calculator at ${qg} sccm gas / ${ql} µL/min water` } : null} />
    </Stack>
  );
}
