/** Reactor Map. Opens on the stage of the current run: the stage revision that run used, its measured parts on one axis, and the
 * run's field of view, Raman spots and probes with clickable evidence. Below it, a separate reference model: 2-D axisymmetric heat
 * conduction + local hydrate kinetics in a sand-packed reactor (geometry of Yin et al. 2018). SIMULATED, coarse, qualitative. */
import { useEffect, useMemo, useState } from 'react';
import { Stack, Title, Text, Card, Group, Badge, NumberInput, SegmentedControl, Slider, Alert, Grid, Loader, Button } from '@mantine/core';
import { IconAlertTriangle } from '@tabler/icons-react';
import { RunPicker } from '../components/evidence/RunPicker';
import { useEvidenceRunChoice } from '../hooks/useRunEvidence';
import { RunStageMap } from '../components/RunStageMap';
import { Heatmap } from '../components/Heatmap';
import { PAPER_STEP_F1, simulateMap, type MapResult } from '../utils/sandHydrateModel';

type Field = 'T' | 'sH' | 'sA' | 'sG';
const FIELDS: { value: Field; label: string; unit: string }[] = [
  { value: 'sH', label: 'Hydrate S_H', unit: '–' },
  { value: 'T', label: 'Temperature', unit: 'K' },
  { value: 'sA', label: 'Water S_A', unit: '–' },
  { value: 'sG', label: 'Gas S_G', unit: '–' },
];

export function ReactorMap({ runKey = null }: { runKey?: string | null }) {
  const { runKey: named, rows, setRun } = useEvidenceRunChoice();
  const shown = named ?? runKey;                                         // the run in the address, else the run in focus
  const [fa, setFa] = useState<number>(1.0);
  const [kEff, setKEff] = useState<number>(2.5);
  const [hours, setHours] = useState<number>(6);
  const [field, setField] = useState<Field>('sH');
  const [snap, setSnap] = useState<number>(0);
  const [result, setResult] = useState<MapResult | null>(null);
  const [busy, setBusy] = useState<boolean>(true);
  // the inputs of the simulation that was last asked for; editing the fields alone does not re-run it
  const [runSpec, setRunSpec] = useState(() => ({ fa, kEff, hours }));

  // Run the simulation off the first paint so the page shows a spinner instead of freezing.
  useEffect(() => {
    const id = setTimeout(() => {
      const r = simulateMap({
        kin: { ...PAPER_STEP_F1, fa: runSpec.fa }, p0_pa: 9.5e6, t0_k: 288.2, sA_top: 0.3, sA_bottom: 0.6,
        sH0: 1e-3, k_eff: runSpec.kEff, duration_h: runSpec.hours,
      });
      setResult(r);
      setSnap(r.snaps.length - 1);
      setBusy(false);
    }, 20);
    return () => clearTimeout(id);
  }, [runSpec]);

  const s = result?.snaps[Math.min(snap, (result?.snaps.length ?? 1) - 1)];
  const range = useMemo(() => {
    if (!result || !s) return { min: 0, max: 1 };
    if (field === 'T') return { min: 274, max: 289 };
    if (field === 'sH') return { min: 0, max: Math.max(0.5, result.sH_final_max) };
    return { min: 0, max: 1 };
  }, [result, s, field]);
  const info = FIELDS.find((f) => f.value === field)!;

  return (
    <Stack gap="md">
      <Title order={2}>Reactor Map</Title>
      <Group><RunPicker rows={rows} value={shown} onChange={setRun} /></Group>
      <RunStageMap key={shown ?? ''} runKey={shown} />
      <Group justify="space-between" data-testid="reactor-reference-model">
        <Title order={4}>Reference model: simulated sand reactor (separate from the run record above)</Title>
        <Badge color="orange" variant="light">SIMULATED · coarse 2-D model</Badge>
      </Group>
      <Alert color="yellow" icon={<IconAlertTriangle size={16} />} title="Qualitative only">
        18 × 32 axisymmetric grid of the 102 mm × 120 mm Yin et al. (2018) sand reactor during Step F1 (cooling from 288 K to 274.5 K).
        Uniform pressure, wall-cooled boundaries, local kinetics. It will not reproduce the paper's TOUGH+Hydrate fields exactly; it shows the
        same mechanism — hydrate builds up first and most at the cooled walls, so the assumption of uniform hydrate saturation fails.
      </Alert>
      <Grid>
        <Grid.Col span={{ base: 12, md: 4 }}>
          <Card withBorder>
            <Stack gap="xs">
              <Text fw={600}>Model inputs</Text>
              <NumberInput label="F_A (area adjustment)" value={fa} onChange={(v) => setFa(Number(v) || 0.01)} min={0.01} step={0.1} decimalScale={2} />
              <NumberInput label="Effective conductivity (W/m·K)" description="paper fitted 2.5" value={kEff} onChange={(v) => setKEff(Number(v) || 2.5)} min={0.3} max={5} step={0.1} />
              <NumberInput label="Duration (h)" value={hours} onChange={(v) => setHours(Math.min(Math.max(Number(v) || 6, 1), 12))} min={1} max={12} />
              <Button onClick={() => { setBusy(true); setRunSpec({ fa, kEff, hours }); }} loading={busy}>Run simulation</Button>
              <Text size="xs" c="dimmed">Initial: 9.5 MPa, 288.2 K, water saturation 0.30 (top) to 0.60 (bottom) after stabilization, as in the paper's Fig. 10.</Text>
            </Stack>
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 8 }}>
          <Card withBorder>
            {busy || !result || !s ? (
              <Group justify="center" p="xl"><Loader /><Text>Simulating…</Text></Group>
            ) : (
              <Stack gap="sm">
                <SegmentedControl value={field} onChange={(v) => setField(v as Field)} data={FIELDS.map((f) => ({ value: f.value, label: f.label }))} />
                <Group justify="center">
                  <Heatmap values={s[field]} nr={result.nr} nz={result.nz} min={range.min} max={range.max}
                    unit={info.unit} label={`${info.label} map at ${s.t_h.toFixed(2)} hours`} />
                </Group>
                <Text size="sm" ta="center">
                  t = {s.t_h.toFixed(2)} h · P = {s.p_mpa.toFixed(2)} MPa · axis at centre, cooled wall at left and right edges, top of reactor up
                </Text>
                <Slider value={snap} onChange={setSnap} min={0} max={result.snaps.length - 1} label={(v) => `${result.snaps[v].t_h.toFixed(2)} h`} />
                <Text size="sm">
                  Final hydrate saturation range: {result.sH_final_min.toFixed(2)} (min) to {result.sH_final_max.toFixed(2)} (max).
                  The paper reports 0.49 next to the cooling fluid and 0.10 at the centre of the reactor.
                </Text>
              </Stack>
            )}
          </Card>
        </Grid.Col>
      </Grid>
    </Stack>
  );
}
