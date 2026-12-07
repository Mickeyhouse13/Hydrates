/** Hydrate Growth page — equilibrium, induction, subcooling. */
import { useEffect, useState } from 'react';
import { Stack, Title, Grid, Card, Text, Group, Badge, NumberInput, Button, SegmentedControl } from '@mantine/core';
import { useSearchParams } from 'react-router-dom';
import { RunAnalysis } from '../components/growth/RunAnalysis';
import { TimeChart } from '../components/TimeChart';
import type { Series } from '../components/TimeChart';
import { SampleDisplay } from '../components/SampleDisplay';
import { get } from '../utils/api';
import type { TelemetryFrame, Sample } from '../types';

const SUB_SERIES: Series[] = [
  { label: 'T rail', unit: '°C', color: '#e03131', channel: 't_rail_c' },
  { label: 'T eq (calc)', unit: '°C', color: '#1c7ed6', channel: 't_eq_c' },
];

interface EqResult {
  t_eq_c: number;
  p_bar: number;
  kind: string;
  limitations?: string[];
}

interface FluidResult {
  t_fluid_c: number;
  sigma_k: number;
  kind: string;
}

interface SolubilityResult {
  available: boolean;
  c_star_mol_m3?: number;
  extrapolated?: boolean;
  basis?: string;
  p_bar?: number;
  reason?: string;
}

interface NucleationResult {
  available: boolean;
  supersaturation?: number;
  critical_radius_nm?: number;
  nucleation_rate_m3_s?: number;
  subcooling_k?: number;
  note?: string;
  basis?: string;
  reason?: string;
}

interface Props {
  frames: TelemetryFrame[];
}

const INITIAL_PRESSURE = 80;
const INITIAL_SUBCOOL = 2;

async function requestCalculator(pressure: number, subcoolK: number) {
  const out: { eq: EqResult | null; sol: SolubilityResult | null; nucl: NucleationResult | null } = { eq: null, sol: null, nucl: null };
  try { out.eq = await get<EqResult>(`/api/analysis/equilibrium?p_bar=${pressure}`); } catch { /* ignore */ }
  try { out.sol = await get<SolubilityResult>(`/api/analysis/solubility?p_bar=${pressure}`); } catch { /* ignore */ }
  try { out.nucl = await get<NucleationResult>(`/api/analysis/nucleation?p_bar=${pressure}&subcooling_k=${subcoolK}`); } catch { /* ignore */ }
  return out;
}

export function HydrateGrowth({ frames }: Props) {
  const [params, setParams] = useSearchParams();
  const view = params.get('view') === 'run-analysis' ? 'run-analysis' : 'estimates';
  const switchView = (v: string) => { const p = new URLSearchParams(params); if (v === 'estimates') p.delete('view'); else p.set('view', v); setParams(p, { replace: true }); };
  const [eq, setEq] = useState<EqResult | null>(null);
  const [eqLiveRes, setEqLiveRes] = useState<EqResult | null>(null);
  const [fluid, setFluid] = useState<FluidResult | null>(null);
  const [sol, setSol] = useState<SolubilityResult | null>(null);
  const [nucl, setNucl] = useState<NucleationResult | null>(null);
  const [subcoolK, setSubcoolK] = useState<number>(INITIAL_SUBCOOL);
  const [pressure, setPressure] = useState<number>(INITIAL_PRESSURE);
  const latest = frames.length > 0 ? frames[frames.length - 1] : null;
  const pUp = latest?.values["p_up_bar"]?.value ?? null;
  const livePressureBin = pUp != null ? Math.round(pUp * 2) / 2 : null;

  const fetchEq = async () => {
    const r = await requestCalculator(pressure, subcoolK);
    if (r.eq) setEq(r.eq);
    if (r.sol) setSol(r.sol);
    if (r.nucl) setNucl(r.nucl);
  };

  // The calculator runs once when the page opens (initial inputs); afterwards only its Calculate button runs it again.
  useEffect(() => {
    let alive = true;
    void requestCalculator(INITIAL_PRESSURE, INITIAL_SUBCOOL).then((r) => {
      if (!alive) return;
      if (r.eq) setEq(r.eq);
      if (r.sol) setSol(r.sol);
      if (r.nucl) setNucl(r.nucl);
    });
    return () => { alive = false; };
  }, []);

  // A standalone calculator pressure is NOT the pressure of the current experiment.
  // Derive on-screen subcooling only from measured p_up + the modeled fluid estimate.
  const liveValid = livePressureBin != null && livePressureBin > 0;
  useEffect(() => {
    let cancelled = false;
    if (livePressureBin == null || livePressureBin <= 0) return;
    get<EqResult>(`/api/analysis/equilibrium?p_bar=${livePressureBin}`)
      .then((model) => { if (!cancelled) setEqLiveRes(model); })
      .catch(() => { if (!cancelled) setEqLiveRes(null); });
    return () => { cancelled = true; };
  }, [livePressureBin]);
  const eqLive = liveValid ? eqLiveRes : null;

  // The modeled fluid temperature follows each new sample.
  const latestTs = latest?.t_s;
  const tRailNow = latest?.values['t_rail_c']?.value ?? null;
  useEffect(() => {
    if (latestTs === undefined || tRailNow === null) return;
    let alive = true;
    get<FluidResult>(`/api/analysis/fluid_temperature?t_rail_c=${tRailNow}`)
      .then((r) => { if (alive) setFluid(r); })
      .catch(() => { /* keep the last estimate */ });
    return () => { alive = false; };
  }, [latestTs, tRailNow]);

  const tRailSample = latest?.values['t_rail_c'] ?? null;
  const fluidTemp = fluid?.t_fluid_c ?? null;
  const subcooling = eqLive?.t_eq_c != null && fluidTemp != null ? eqLive.t_eq_c - fluidTemp : null;

  // Build a synthetic sample for equilibrium display
  const eqSample: Sample | null = eqLive && eqLive.t_eq_c != null ? {
    t_s: latest?.t_s ?? 0, channel: 't_eq_c', value: eqLive.t_eq_c,
    kind: "estimated", quality: 'ok', source: 'equilibrium_calc',
  } : null;

  const fluidSample: Sample | null = fluid ? {
    t_s: latest?.t_s ?? 0, channel: 't_fluid_est_c', value: fluid.t_fluid_c,
    kind: 'estimated', quality: 'ok', source: 'fluid_estimate',
  } : null;

  const viewSwitch = (
    <SegmentedControl value={view} onChange={switchView} data-testid="growth-view"
      data={[{ value: 'estimates', label: 'Estimates' }, { value: 'run-analysis', label: 'Run Analysis' }]} />
  );
  if (view === 'run-analysis') {
    return (
      <Stack gap="md">
        <Title order={3}>Hydrate Growth</Title>
        {viewSwitch}
        <RunAnalysis />
      </Stack>
    );
  }
  return (
    <Stack gap="md">
      <Title order={3}>Hydrate Growth</Title>
      {viewSwitch}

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
            <Text size="xs" c="dimmed">Modeled subcooling at current upstream pressure</Text>
            <Text size="xl" fw={700} c={subcooling != null && subcooling > 0 ? 'cyan' : 'gray'}>
              {subcooling != null ? `${subcooling.toFixed(1)} K` : '—'}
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
              <NumberInput label="Pressure (bar)" value={pressure} onChange={(v) => setPressure(Number(v))} w={120} size="xs" />
              <NumberInput label="Subcooling (K)" value={subcoolK} onChange={(v) => setSubcoolK(Number(v))} w={120} size="xs" />
              <Button onClick={fetchEq} mt={22} size="xs">Calculate</Button>
            </Group>
            {eq && (
              <Stack gap="xs">
                <Text size="sm">T_eq = {eq.t_eq_c?.toFixed(2) ?? "unavailable"} °C at {eq.p_bar} bar</Text>
                <Text size="xs" c="dimmed">Kind: calculated estimate (not measured equilibrium)</Text>

              </Stack>
            )}
            {sol && sol.available && sol.c_star_mol_m3 != null && (
              <Stack gap={2} mt="xs">
                <Group gap="xs">
                  <Text size="sm">Dissolved CH₄ saturation C* = {sol.c_star_mol_m3.toFixed(1)} mol/m³</Text>
                  {sol.extrapolated && (
                    <Badge size="xs" color="yellow" variant="light">extrapolated</Badge>
                  )}
                </Group>
                <Text size="xs" c="dimmed">Model (Böttger 2016 fit), not measured</Text>
              </Stack>
            )}
            {nucl && nucl.available && nucl.supersaturation != null && (
              <Stack gap={2} mt="xs">
                <Text size="sm">
                  Nucleation driving force: σ = {nucl.supersaturation.toFixed(3)}
                  {nucl.critical_radius_nm != null && nucl.supersaturation > 0
                    ? `, r* = ${nucl.critical_radius_nm.toFixed(1)} nm` : ''}
                </Text>
                <Text size="xs" c="dimmed">CNT model — absolute rate UNVALIDATED (σ_sl, J0 assumed)</Text>
              </Stack>
            )}
          </Card>
        </Grid.Col>

        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder p="sm">
            <Title order={5} mb="xs">Growth State</Title>
            <Text size="sm">
              These are model predictions, not evidence of measured hydrate formation. Hydrate formation may be favored when the estimated fluid temperature is below modeled equilibrium.
              The subcooling drives the thermodynamic force for
              nucleation and growth. Induction time depends on
              subcooling magnitude, gas composition, and capillary geometry.
            </Text>
            {subcooling != null && (
              <Badge mt="sm" size="lg" color={subcooling > 2 ? 'cyan' : subcooling > 0 ? 'blue' : 'gray'}>
                {subcooling > 2 ? 'Calculated subcooling > 2 K — nucleation not guaranteed' :
                 subcooling > 0 ? 'Calculated positive subcooling' :
                 'Calculated nonpositive subcooling'}
              </Badge>
            )}
          </Card>
        </Grid.Col>
      </Grid>
    </Stack>
  );
}
