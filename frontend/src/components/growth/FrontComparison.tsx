/** Kinetics & Figure Studio: saved front-propagation analyses of every run, physical rate against subcooling. Analyses with a rate only in
 *  px/s, without an established subcooling, or outside the chosen flow range stay in the table with the reason and are not plotted. */
import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Alert, Anchor, Badge, Button, Card, Group, NativeSelect, Stack, Table, Text, TextInput } from '@mantine/core';
import { IconDownload } from '@tabler/icons-react';
import { portalApi } from '../../utils/portalApi';
import type { FrontCompare, FrontCompareQuery } from '../../types/portal';
import { RateSubcoolingChart } from './RateSubcoolingChart';

const n = (v: number | null, d = 2) => (v === null ? '—' : v.toFixed(d));

export function FrontComparison() {
  const [q, setQ] = useState<FrontCompareQuery>({ basis: 'rail', source: '', waterMin: '', waterMax: '', methaneMin: '', methaneMax: '' });
  const [data, setData] = useState<{ key: string; res: FrontCompare | null; error: string | null } | null>(null);
  const [sel, setSel] = useState<number | null>(null);
  const key = JSON.stringify(q);
  useEffect(() => {
    let alive = true;
    void portalApi.frontCompare(q).then((r) => { if (alive) setData({ key, res: r.ok ? r.data : null, error: r.ok ? null : r.error.error }); });
    return () => { alive = false; };
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  const cur = data && data.key === key ? data : null;
  const rows = cur?.res?.rows ?? [];
  const chosen = rows.find((r) => r.analysis_id === sel) ?? null;
  const set = (patch: Partial<FrontCompareQuery>) => setQ((p) => ({ ...p, ...patch }));
  return (
    <Stack gap="sm" data-testid="front-comparison">
      <Text size="sm" c="dimmed">
        Did the hydrate front move faster at greater subcooling? Each point is one saved Run Analysis: its measured rate (µm/s) against the subcooling during that exact
        fit interval. Only analyses with a physical rate and an established subcooling are plotted; rates in px/s never are. Every point carries its data source (simulated and imported runs are never mixed unlabelled); narrow the source and the flow range to compare like with like.
      </Text>
      <Card withBorder p="sm">
        <Group gap="sm" align="flex-end" wrap="wrap">
          <NativeSelect size="xs" label="Subcooling temperature basis" value={q.basis} onChange={(e) => set({ basis: e.currentTarget.value as FrontCompareQuery['basis'] })} data-testid="fc-basis"
            data={[{ value: 'rail', label: 'Rail temperature (measured)' }, { value: 'fluid_estimate', label: 'Fluid temperature (ESTIMATE, provisional)' }]} w={230} />
          <NativeSelect size="xs" label="Data source" value={q.source} onChange={(e) => set({ source: e.currentTarget.value as FrontCompareQuery['source'] })} data-testid="fc-source"
            data={[{ value: '', label: 'All sources (labelled)' }, { value: 'CSV_IMPORT', label: 'Imported data (review) only' }, { value: 'SIMULATION', label: 'Simulation only' }]} w={210} />
          <TextInput size="xs" label="Water flow from (µL/min)" value={q.waterMin} onChange={(e) => set({ waterMin: e.currentTarget.value })} w={150} data-testid="fc-water-min" />
          <TextInput size="xs" label="to" value={q.waterMax} onChange={(e) => set({ waterMax: e.currentTarget.value })} w={90} data-testid="fc-water-max" />
          <TextInput size="xs" label="Methane flow from (sccm)" value={q.methaneMin} onChange={(e) => set({ methaneMin: e.currentTarget.value })} w={150} data-testid="fc-methane-min" />
          <TextInput size="xs" label="to" value={q.methaneMax} onChange={(e) => set({ methaneMax: e.currentTarget.value })} w={90} data-testid="fc-methane-max" />
          <Button size="xs" variant="light" component="a" href={portalApi.frontCompareCsvUrl(q)} download leftSection={<IconDownload size={14} />} data-testid="fc-csv">Export CSV</Button>
        </Group>
      </Card>
      {cur?.error && <Alert color="red" variant="light">{cur.error}</Alert>}
      {cur?.res && (
        <>
          <Group gap="xs">
            <Badge variant="light" data-testid="fc-count">{cur.res.n_plotted} of {cur.res.n_total} saved analyses plotted</Badge>
            <Text size="xs" c="dimmed">Subcooling basis: {cur.res.subcooling_basis === 'rail' ? 'rail sensor reading (measured at the rail, not in the fluid)' : 'fluid temperature ESTIMATED from the rail (provisional: unvalidated 0.34 K offset)'}</Text>
          </Group>
          <Card withBorder p="sm">
            <RateSubcoolingChart rows={rows} onSelect={setSel} selected={sel} />
            <Text size="xs" c="dimmed" mt={4}>Filled points: imported data (review); hollow points: simulation. Vertical bars: ±1σ of the rate, including the pixel-scale calibration. Horizontal bars: spread of the subcooling over the fit interval (sensor accuracy and equilibrium-model uncertainty are not included).</Text>
          </Card>
          {chosen && (
            <Card withBorder p="sm" data-testid="fc-detail">
              <Text size="sm" fw={600}>Analysis #{chosen.analysis_id} · run {chosen.run_id ?? chosen.experiment_id}</Text>
              <Text size="xs">Fit interval {n(chosen.interval.t_from_s, 1)} to {n(chosen.interval.t_to_s, 1)} s · calibration {chosen.calibration_reference ?? '—'} ({n(chosen.um_per_px, 3)} ± {n(chosen.um_per_px_sigma, 3)} µm/px)</Text>
              <Group gap="md" mt={4}>
                <Anchor size="xs" component={Link} to={chosen.analysis_link} data-testid="fc-open-analysis">Open analysis</Anchor>
                {chosen.chart_link && <Anchor size="xs" component={Link} to={chosen.chart_link} data-testid="fc-open-chart">Thermal &amp; Pressure window</Anchor>}
                {chosen.frame_links.slice(0, 1).map((l) => <Anchor key={l} size="xs" component={Link} to={l}>First source frame</Anchor>)}
                <Text size="xs" c="dimmed">{chosen.frame_ids.length} source frames</Text>
              </Group>
            </Card>
          )}
          <Table withTableBorder striped fz="xs" data-testid="fc-table">
            <Table.Thead>
              <Table.Tr><Table.Th>#</Table.Th><Table.Th>Run</Table.Th><Table.Th>Source</Table.Th><Table.Th>Rate (µm/s)</Table.Th><Table.Th>± 1σ</Table.Th><Table.Th>Subcooling (K)</Table.Th><Table.Th>Pressure (bar)</Table.Th>
                <Table.Th>Water µL/min</Table.Th><Table.Th>CH₄ sccm</Table.Th><Table.Th>Plotted</Table.Th></Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.map((r) => (
                <Table.Tr key={r.analysis_id} data-testid="fc-row" data-plotted={r.plotted ? 'yes' : 'no'} onClick={() => setSel(r.analysis_id)} style={{ cursor: 'pointer' }}>
                  <Table.Td>{r.analysis_id}</Table.Td><Table.Td>{r.run_id ?? r.experiment_id}</Table.Td>
                  <Table.Td data-testid="fc-source-cell"><Badge size="xs" variant="light" color={r.source_mode === 'SIMULATION' ? 'violet' : 'blue'}>{r.source_label}</Badge></Table.Td>
                  <Table.Td>{r.rate_um_s !== null ? n(r.rate_um_s) : r.rate_px_s !== null ? `${n(r.rate_px_s, 3)} px/s (not plotted)` : '—'}</Table.Td>
                  <Table.Td>{n(r.rate_sigma_total_um_s)}</Table.Td>
                  <Table.Td>{n(r.subcooling_k)}{r.subcooling_k !== null ? ` ± ${n(r.subcooling_spread_k)}` : ''}</Table.Td>
                  <Table.Td>{n(r.pressure_mean_bar, 1)}</Table.Td><Table.Td>{n(r.flow_water_ul_min, 3)}</Table.Td><Table.Td>{n(r.flow_methane_sccm, 3)}</Table.Td>
                  <Table.Td>{r.plotted ? <Badge size="xs" color="green" variant="light">plotted</Badge> : <Text size="xs" c="dimmed" data-testid="fc-reason">{r.exclusion_reason}</Text>}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
          {rows.length === 0 && <Text size="sm" c="dimmed" data-testid="fc-empty">No saved analyses yet. Save one from Hydrate Growth → Run Analysis.</Text>}
        </>
      )}
    </Stack>
  );
}
