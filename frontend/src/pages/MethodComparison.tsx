/** Experimental Method Comparison — Chen et al. (2017) conditions side-by-side with
 * MH-100 conditions, for experimental planning and manuscript support. Nothing here
 * implies MH-100 will reproduce Chen's rates or flow regime; see each row's note. */
import { useEffect, useState } from 'react';
import {
  Stack, Title, Text, Card, Table, NumberInput, Group, Badge, Loader, Alert,
} from '@mantine/core';
import { IconAlertTriangle } from '@tabler/icons-react';
import { protocolApi } from '../utils/api';
import type { ComparisonRow } from '../types';
import { CompareMyRuns } from '../components/comparison/CompareMyRuns';

export function MethodComparison() {
  const [pressureBar, setPressureBar] = useState(60.8);
  const [subcoolingK, setSubcoolingK] = useState(3.0);
  const [idUm, setIdUm] = useState(100.0);
  const [lCoolMm, setLCoolMm] = useState(50.0);
  const [qCh4, setQCh4] = useState(1.84);
  const [qH2o, setQH2o] = useState(1.0);
  const [rows, setRows] = useState<ComparisonRow[] | null>(null);
  const [loading, setLoading] = useState(false);

  const refresh = async () => {
    setLoading(true);
    try {
      const r = await protocolApi.comparison({
        pressure_bar: pressureBar, subcooling_k: subcoolingK, id_um: idUm,
        l_cool_mm: lCoolMm, q_ch4_ul_min: qCh4, q_h2o_ul_min: qH2o,
      });
      setRows(r.rows as ComparisonRow[]);
    } catch { /* ignore */ }
    setLoading(false);
  };

  useEffect(() => { const id = setTimeout(() => void refresh(), 0); return () => clearTimeout(id); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <Stack gap="md">
      <Title order={3}>Method Comparison</Title>
      <Card withBorder>
        <Group justify="space-between" mb="xs">
          <Title order={4}>Compare My Runs: uncoated vs coated capillaries</Title>
          <Badge color="green" variant="light">MEASURED · reviewed runs</Badge>
        </Group>
        <CompareMyRuns />
      </Card>
      <Group justify="space-between" mt="md">
        <Title order={4}>Literature reference: Chen et al. (2017)</Title>
        <Badge color="orange" variant="light">REFERENCE</Badge>
      </Group>
      <Text size="sm" c="dimmed">
        Chen, Pinho &amp; Hartman (2017) published conditions beside the MH-100 capillary at the same
        pressure and subcooling. Rows marked "published only" or "published vs design-target" are not
        a prediction of MH-100 performance — see each row's note.
      </Text>

      <Card withBorder p="md">
        <Group gap="sm" wrap="wrap" align="flex-end">
          <NumberInput label="Pressure (bar abs)" value={pressureBar} onChange={(v) => setPressureBar(Number(v) || 0)} min={1} max={150} step={0.5} w={140} />
          <NumberInput label="Subcooling (K)" value={subcoolingK} onChange={(v) => setSubcoolingK(Number(v) || 0)} min={0.5} max={10} step={0.5} w={120} />
          <NumberInput label="MH-100 ID (µm)" value={idUm} onChange={(v) => setIdUm(Number(v) || 0)} min={25} max={500} step={5} w={130} />
          <NumberInput label="Cooled length (mm)" value={lCoolMm} onChange={(v) => setLCoolMm(Number(v) || 0)} min={5} max={200} step={5} w={150} />
          <NumberInput label="CH4 flow (µL/min)" value={qCh4} onChange={(v) => setQCh4(Number(v) || 0)} min={0.01} max={100} step={0.1} w={140} />
          <NumberInput label="H2O flow (µL/min)" value={qH2o} onChange={(v) => setQH2o(Number(v) || 0)} min={0.01} max={100} step={0.1} w={140} />
          <Group gap="xs">
            {loading && <Loader size="xs" />}
            <Badge variant="light" style={{ cursor: 'pointer' }} onClick={refresh}>Recompute</Badge>
          </Group>
        </Group>
      </Card>

      <Alert color="yellow" variant="light" icon={<IconAlertTriangle size={16} />}>
        The published-side rates, residence times, and flow regime are apparatus-dependent (Chen et al.'s
        own caveat) and are benchmarks, not predictions, for the MH-100 fused-silica capillary.
      </Alert>

      <Card withBorder p={0}>
        <Table striped highlightOnHover verticalSpacing="sm">
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Dimension</Table.Th>
              <Table.Th>Chen et al. (2017)</Table.Th>
              <Table.Th>MH-100</Table.Th>
              <Table.Th>Note</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {(rows ?? []).map((r) => (
              <Table.Tr key={r.dimension}>
                <Table.Td><Text size="sm" fw={600}>{r.dimension}</Text></Table.Td>
                <Table.Td><Text size="sm">{r.chen_2017}</Text></Table.Td>
                <Table.Td><Text size="sm">{r.mh100}</Text></Table.Td>
                <Table.Td>
                  <Stack gap={2}>
                    {r.note && <Text size="xs" c="dimmed">{r.note}</Text>}
                    <Badge size="xs" variant="outline" color={r.basis === 'published vs model' ? 'blue' : r.basis === 'published only' ? 'yellow' : 'gray'}>
                      {r.basis}
                    </Badge>
                  </Stack>
                </Table.Td>
              </Table.Tr>
            ))}
            {rows === null && !loading && (
              <Table.Tr><Table.Td colSpan={4}><Text ta="center" c="dimmed" py="md">No data</Text></Table.Td></Table.Tr>
            )}
          </Table.Tbody>
        </Table>
      </Card>
    </Stack>
  );
}
