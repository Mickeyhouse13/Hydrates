/** Formation Kinetics.
 * First: reviewed induction-time comparisons, built only from Run Review verdicts (which runs entered each group, events and
 * censoring, exclusion reasons and uncertainty), grouped by gas, coating, capillary and cycle at matched pressure and subcooling.
 * Then the per-run kinetics fits.
 * Under Reference Models: equilibrium vs kinetic hydrate formation in a sand-packed reactor, after Yin, Moridis, Tan & Linga,
 * Applied Energy 220 (2018). A lumped 0-D model, SIMULATED output only; the paper's curves are approximate literature data. */
import { useMemo, useState } from 'react';
import { Stack, Title, Text, Card, Group, Badge, NumberInput, SegmentedControl, Alert, Grid, Table, Button } from '@mantine/core';
import { IconAlertTriangle } from '@tabler/icons-react';
import { RunKineticsFit } from '../components/RunKineticsFit';
import { ReviewedComparison } from '../components/kinetics/ReviewedComparison';
import { SimpleChart, type ChartSeries } from '../components/SimpleChart';
import {
  PAPER_STEP_F1, PAPER_F1_PRESSURE_MPA, simulateLumped, bathTemperatureK, type ReactionMode,
} from '../utils/sandHydrateModel';

/** F_A tuned so this simplified model matches the digitized Fig. 11a pressure curve (RMSE ~0.3 MPa).
 * The paper's own TOUGH+Hydrate value (0.23) is tied to that code's internal area calculation. */
const FA_TUNED = 0.4;

/** Optimized F_A schedule from the paper (Table 6, Step F2) — literature values for reference. */
const PAPER_FA_F2 = [
  ['0 – 2 h', '1.5e-3'], ['2 – 6 h', '7.6e-4'], ['6 – 24 h', '2.5e-4'], ['24 – 72 h', '6.0e-5'],
];

export function FormationKinetics({ runKey = null }: { runKey?: string | null }) {
  const [mode, setMode] = useState<ReactionMode>('kinetic');
  const [fa, setFa] = useState<number>(FA_TUNED);
  const [k0, setK0] = useState<number>(PAPER_STEP_F1.k0);
  const [deKj, setDeKj] = useState<number>(PAPER_STEP_F1.de_j_mol / 1000);
  const [phi, setPhi] = useState<number>(PAPER_STEP_F1.phi);
  const [p0, setP0] = useState<number>(9.5);
  const [ua, setUa] = useState<number>(3);
  const [hours, setHours] = useState<number>(6);

  const kin = useMemo(() => ({ ...PAPER_STEP_F1, fa, k0, de_j_mol: deKj * 1000, phi }), [fa, k0, deKj, phi]);
  const input = useMemo(
    () => ({ kin, p0_pa: p0 * 1e6, t0_k: 288.2, sA0: 0.42, sH0: 1e-3, ua_w_k: ua, duration_h: hours }),
    [kin, p0, ua, hours],
  );
  const kinetic = useMemo(() => simulateLumped({ ...input, mode: 'kinetic' }), [input]);
  const equil = useMemo(() => simulateLumped({ ...input, mode: 'equilibrium' }), [input]);
  const sel = mode === 'kinetic' ? kinetic : equil;

  const pSeries: ChartSeries[] = [
    { label: 'Paper Fig. 11a (approx.)', x: PAPER_F1_PRESSURE_MPA.map((d) => d[0]), y: PAPER_F1_PRESSURE_MPA.map((d) => d[1]), color: '#1c7ed6', style: 'points' },
    { label: 'Kinetic model', x: kinetic.t_h, y: kinetic.p_mpa, color: '#212529' },
    { label: 'Equilibrium model', x: equil.t_h, y: equil.p_mpa, color: '#e03131' },
  ];
  const tSeries: ChartSeries[] = [
    { label: 'Reactor T (selected)', x: sel.t_h, y: sel.t_k, color: '#e8590c' },
    { label: 'Cooling fluid T (Fig. 5b, approx.)', x: sel.t_h, y: sel.t_h.map(bathTemperatureK), color: '#1c7ed6', style: 'dashed' },
  ];
  const mSeries: ChartSeries[] = [
    { label: 'Hydrate (g)', x: sel.t_h, y: sel.m_hydrate_g, color: '#212529' },
    { label: 'Water (g)', x: sel.t_h, y: sel.m_water_g, color: '#1c7ed6' },
  ];
  const gSeries: ChartSeries[] = [{ label: 'Free CH4 (g)', x: sel.t_h, y: sel.m_ch4_g, color: '#e03131' }];
  const last = sel.t_h.length - 1;
  const timeTo = (r: typeof sel, target: number) => {
    const i = r.p_mpa.findIndex((p) => p <= target);
    return i < 0 ? '> run' : `${r.t_h[i].toFixed(2)} h`;
  };

  return (
    <Stack gap="md">
      <Group justify="space-between">
        <Title order={2}>Formation Kinetics</Title>
        <Badge color="green" variant="light">MEASURED · reviewed runs</Badge>
      </Group>
      <Card withBorder>
        <Group justify="space-between" mb="xs">
          <Title order={4}>Reviewed induction-time comparison</Title>
          <Badge variant="light" color="indigo">from Run Review verdicts</Badge>
        </Group>
        <ReviewedComparison />
      </Card>
      <RunKineticsFit runKey={runKey} />
      <Group justify="space-between" mt="lg" data-testid="reference-models">
        <Title order={3}>Reference Models</Title>
        <Badge color="orange" variant="light">SIMULATED · literature-based</Badge>
      </Group>
      <Title order={4}>Sand-reactor formation model (Yin et al., 2018), separate from the measurements above</Title>
      <Alert color="yellow" icon={<IconAlertTriangle size={16} />} title="Indicative model, not a prediction for MH-100">
        Lumped 0-D model of Step F1 in the Yin et al. (2018) 1 L sand reactor (excess-water method, 9.5 MPa, cooled from 288 K to 274.5 K).
        It is not the paper's TOUGH+Hydrate simulator, and the comparison data points are read by eye from the paper's figures.
        The capillary reactor has no sand matrix, so only the rate-law behaviour transfers.
      </Alert>

      <Grid>
        <Grid.Col span={{ base: 12, md: 4 }}>
          <Card withBorder>
            <Stack gap="xs">
              <Text fw={600}>Reaction model</Text>
              <SegmentedControl value={mode} onChange={(v) => setMode(v as ReactionMode)}
                data={[{ label: 'Kinetic', value: 'kinetic' }, { label: 'Equilibrium', value: 'equilibrium' }]} />
              <NumberInput label="F_A (area adjustment)" description={`paper TOUGH+Hydrate value 0.23; tuned here ${FA_TUNED}`}
                value={fa} onChange={(v) => setFa(Number(v) || 0)} min={0.001} step={0.05} decimalScale={3} />
              <NumberInput label="K0 (mol/m²·Pa·s)" value={k0} onChange={(v) => setK0(Number(v) || 0)} min={1} step={1000} />
              <NumberInput label="Activation energy ΔE (kJ/mol)" value={deKj} onChange={(v) => setDeKj(Number(v) || 0)} min={10} max={200} step={1} />
              <NumberInput label="Porosity φ" value={phi} onChange={(v) => setPhi(Number(v) || 0.44)} min={0.2} max={0.6} step={0.01} decimalScale={3} />
              <NumberInput label="Initial pressure (MPa)" value={p0} onChange={(v) => setP0(Number(v) || 9.5)} min={4} max={12} step={0.1} />
              <NumberInput label="Reactor–bath conductance UA (W/K)" value={ua} onChange={(v) => setUa(Number(v) || 3)} min={0.5} max={30} step={0.5} />
              <NumberInput label="Duration (h)" value={hours} onChange={(v) => setHours(Math.min(Math.max(Number(v) || 6, 1), 24))} min={1} max={24} />
              <Button variant="light" onClick={() => { setFa(FA_TUNED); setK0(PAPER_STEP_F1.k0); setDeKj(81); setPhi(0.448); setP0(9.5); setUa(3); setHours(6); }}>
                Reset to defaults
              </Button>
            </Stack>
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 8 }}>
          <Card withBorder>
            <SimpleChart title="Pressure during cooling and hydrate formation" series={pSeries} xLabel="Time (h)" yLabel="Pressure (MPa)" />
            <Text size="xs" c="dimmed">
              Equilibrium reaction (red) drains pressure far faster than the experiment; only a kinetic reaction reproduces the slow decline — the paper's central result.
            </Text>
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder>
            <SimpleChart title={`Temperature (${mode})`} series={tSeries} xLabel="Time (h)" yLabel="Temperature (K)" height={240} />
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder>
            <SimpleChart title={`Hydrate and water mass (${mode})`} series={mSeries} xLabel="Time (h)" yLabel="Mass (g)" height={240} />
            <SimpleChart series={gSeries} xLabel="Time (h)" yLabel="Free CH4 (g)" height={160} />
          </Card>
        </Grid.Col>
      </Grid>

      <Card withBorder>
        <Text fw={600} mb="xs">Summary ({mode})</Text>
        <Table withTableBorder>
          <Table.Tbody>
            <Table.Tr><Table.Td>Final pressure</Table.Td><Table.Td>{sel.p_mpa[last].toFixed(2)} MPa</Table.Td></Table.Tr>
            <Table.Tr><Table.Td>Time to reach 5 MPa / 3.5 MPa</Table.Td><Table.Td>{timeTo(sel, 5)} / {timeTo(sel, 3.5)}</Table.Td></Table.Tr>
            <Table.Tr><Table.Td>Hydrate formed</Table.Td><Table.Td>{sel.m_hydrate_g[last].toFixed(0)} g (bulk hydrate saturation {sel.s_h[last].toFixed(2)})</Table.Td></Table.Tr>
            <Table.Tr><Table.Td>Peak reactor temperature rise vs bath</Table.Td><Table.Td>{Math.max(...sel.t_k.map((t, i) => t - bathTemperatureK(sel.t_h[i]))).toFixed(1)} K (exothermic hydrate heat)</Table.Td></Table.Tr>
            <Table.Tr><Table.Td>CH4 mass-balance check</Table.Td><Table.Td>{sel.ch4_balance_error.toExponential(1)} relative error</Table.Td></Table.Tr>
          </Table.Tbody>
        </Table>
      </Card>

      <Card withBorder>
        <Text fw={600} mb="xs">F_A decay in the paper (Step F2, Table 6) — literature values</Text>
        <Table withTableBorder>
          <Table.Thead><Table.Tr><Table.Th>Interval</Table.Th><Table.Th>F_A</Table.Th></Table.Tr></Table.Thead>
          <Table.Tbody>{PAPER_FA_F2.map(([a, b]) => <Table.Tr key={a}><Table.Td>{a}</Table.Td><Table.Td>{b}</Table.Td></Table.Tr>)}</Table.Tbody>
        </Table>
        <Text size="xs" c="dimmed" mt="xs">
          F_A falls by ~25× over 72 h as the driving force and reactive surface shrink, so one fixed rate constant cannot describe a multi-day run.
        </Text>
      </Card>
    </Stack>
  );
}
