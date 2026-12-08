/** Formation Kinetics from saved runs: choose saved front analyses (each a run interval with a physical rate and measured subcooling), fit
 *  v = K·ΔTⁿ with the repository's own fit, and save inputs, parameters, uncertainty and residuals with the open run. Rates in px/s are never fitted. */
import { useCallback, useEffect, useState } from 'react';
import { Alert, Badge, Button, Card, Checkbox, Group, NumberInput, Stack, Table, Text } from '@mantine/core';
import { portalApi } from '../utils/portalApi';
import type { FrontCompareRow, KineticsFit } from '../types/portal';

const rid = () => (crypto.randomUUID ? crypto.randomUUID() : `r-${Date.now()}-${Math.random()}`);
const g = (v: number) => Number(v.toPrecision(4));

export function RunKineticsFit({ runKey }: { runKey: string | null }) {
  const [rows, setRows] = useState<FrontCompareRow[]>([]);
  const [picked, setPicked] = useState<number[]>([]);
  const [tol, setTol] = useState<number | string>(2);
  const [fit, setFit] = useState<KineticsFit | null>(null);
  const [saved, setSaved] = useState<KineticsFit[]>([]);
  const [err, setErr] = useState<string | null>(null);

  const reload = useCallback(() => {
    void portalApi.frontCompare({ basis: 'rail', source: '', waterMin: '', waterMax: '', methaneMin: '', methaneMax: '' }).then((r) => { if (r.ok) setRows(r.data.rows.filter((x) => x.plotted)); });
    if (runKey) void portalApi.kineticsFits(runKey).then((r) => { if (r.ok) setSaved(r.data.fits); });
  }, [runKey]);
  useEffect(() => { reload(); }, [reload]);

  const body = { analysis_ids: picked, subcooling_basis: 'rail', pressure_tol_bar: Number(tol) };
  const compute = async () => {
    if (!runKey) return;
    setErr(null);
    const r = await portalApi.computeKineticsFit(runKey, body);
    if (!r.ok) { setFit(null); setErr(r.error.error); } else setFit(r.data.fit);
  };
  const save = async () => {
    if (!runKey) return;
    setErr(null);
    const r = await portalApi.saveKineticsFit(runKey, { ...body, request_id: rid() });
    if (!r.ok) setErr(r.error.error); else reload();
  };

  return (
    <Card withBorder p="sm" data-testid="run-kinetics-fit">
      <Stack gap="sm">
        <Group justify="space-between"><Text fw={600} size="sm">Fit from saved runs (MH-100 measurements)</Text><Badge variant="light" color="teal">measured, not simulated</Badge></Group>
        {!runKey && <Alert color="gray" variant="light" data-testid="kfit-none">Open a saved run to save a fit with it. You can still preview a fit below.</Alert>}
        {rows.length === 0 ? <Text size="xs" c="dimmed" data-testid="kfit-empty">No saved front analyses with a physical rate and a measured subcooling yet.</Text> : (
          <Table withRowBorders={false} fz="xs"><Table.Tbody>
            {rows.map((r) => (
              <Table.Tr key={r.analysis_id}>
                <Table.Td><Checkbox size="xs" aria-label={`Use analysis ${r.analysis_id}`} data-testid={`kfit-pick-${r.analysis_id}`} checked={picked.includes(r.analysis_id)}
                  onChange={(e) => { const on = e.currentTarget.checked; setPicked((p) => on ? [...p, r.analysis_id] : p.filter((i) => i !== r.analysis_id)); }} /></Table.Td>
                <Table.Td>#{r.analysis_id} · {r.run_id}</Table.Td>
                <Table.Td>{r.source_label}</Table.Td>
                <Table.Td>{r.rate_um_s !== null ? g(r.rate_um_s) : '–'} µm/s</Table.Td>
                <Table.Td>ΔT {r.subcooling_k !== null ? g(r.subcooling_k) : '–'} K</Table.Td>
                <Table.Td>{r.pressure_mean_bar !== null ? g(r.pressure_mean_bar) : '–'} bar</Table.Td>
              </Table.Tr>))}
          </Table.Tbody></Table>)}
        <Group align="end" gap="xs">
          <NumberInput label="Pressure tolerance (bar)" size="xs" w={150} value={tol} onChange={setTol} min={0} />
          <Button size="xs" variant="light" disabled={!runKey || picked.length < 3} data-testid="kfit-compute" onClick={() => void compute()}>Fit selected (≥ 3)</Button>
          <Button size="xs" disabled={!runKey || !fit} data-testid="kfit-save" onClick={() => void save()}>Save fit with this run</Button>
        </Group>
        {err && <Alert color="red" variant="light" data-testid="kfit-error">{err}</Alert>}
        {fit && <FitView fit={fit} testid="kfit-result" />}
        {saved.map((f) => <FitView key={f.id} fit={f} testid="kfit-saved" />)}
      </Stack>
    </Card>
  );
}

function FitView({ fit, testid }: { fit: KineticsFit; testid: string }) {
  const r = fit.result;
  return (
    <Stack gap={2} data-testid={testid}>
      <Text size="xs"><b>{testid === 'kfit-saved' ? 'Saved fit' : 'Preview'}:</b> {fit.model} · K = {g(r.K)} ± {g(r.sigma_K)} · n = {g(r.n)} ± {g(r.sigma_n)} · R² = {g(r.r_squared)} · {r.n_points} points · {fit.pressure_range_bar[0].toFixed(1)}–{fit.pressure_range_bar[1].toFixed(1)} bar</Text>
      <Text size="xs" c="dimmed">{fit.label}. Residuals (µm/s): {fit.inputs.map((i) => `#${i.analysis_id} ${g(i.residual_um_s)}`).join(', ')}</Text>
    </Stack>
  );
}
