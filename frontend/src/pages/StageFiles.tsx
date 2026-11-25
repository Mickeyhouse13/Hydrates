/** Rev B stage files: STL downloads, BOM and thermistor calibration procedure.
 *
 * Read-only. Everything here is served by backend/mh100_app/stage_api.py from the repository; nothing
 * is sent to an instrument. The geometry is PLANNING_ONLY (no slicer run, no measured fit). */
import { useEffect, useState } from 'react';
import { Stack, Title, Card, Text, Badge, Group, Table, Alert, Anchor, Code, Tabs } from '@mantine/core';
import { IconAlertTriangle } from '@tabler/icons-react';
import { get } from '../utils/api';

const BASE = import.meta.env.VITE_API_URL || '';

interface StageFile { path: string; name: string; group: string; bytes: number; kind: string }
interface StageGroup { id: string; title: string; description: string; print_ready: boolean; files: StageFile[] }
interface Manifest { status: string; groups: StageGroup[]; has_bom: boolean; has_calibration: boolean }
type BomRow = Record<string, string>;

export function StageFiles() {
  const [manifest, setManifest] = useState<Manifest | null>(null);
  const [bom, setBom] = useState<BomRow[]>([]);
  const [calibration, setCalibration] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    get<Manifest>('/api/stage/manifest').then(setManifest).catch((e) => setError(String(e)));
    get<{ rows: BomRow[] }>('/api/stage/bom').then((r) => setBom(r.rows)).catch(() => {});
    get<{ markdown: string }>('/api/stage/calibration').then((r) => setCalibration(r.markdown)).catch(() => {});
  }, []);

  return (
    <Stack gap="md">
      <Title order={3}>Rev B Stage Files</Title>
      <Alert icon={<IconAlertTriangle size={16} />} color="orange" variant="light">
        <Text size="sm" fw={600}>PLANNING ONLY</Text>
        <Text size="xs">
          Geometry has not been through a slicer or a measured fit. The Rev B capillary is NONPRESSURIZED.
          Print the fit coupons before the full platform. The grouped assembly view is not a print set.
        </Text>
      </Alert>
      {error && <Alert color="red">{error}</Alert>}

      <Tabs defaultValue="files">
        <Tabs.List>
          <Tabs.Tab value="files">STL files</Tabs.Tab>
          <Tabs.Tab value="bom">Bill of materials</Tabs.Tab>
          <Tabs.Tab value="calibration">Temperature calibration</Tabs.Tab>
        </Tabs.List>

        <Tabs.Panel value="files" pt="md">
          <Stack gap="md">
            {manifest?.groups.map((g) => (
              <Card key={g.id} withBorder p="sm">
                <Group justify="space-between" mb={4}>
                  <Title order={5}>{g.title}</Title>
                  <Badge color={g.print_ready ? 'green' : 'gray'}>{g.print_ready ? 'printable' : 'reference only'}</Badge>
                </Group>
                <Text size="xs" c="dimmed" mb="xs">{g.description}</Text>
                <Table withTableBorder>
                  <Table.Tbody>
                    {g.files.map((f) => (
                      <Table.Tr key={f.path}>
                        <Table.Td><Anchor href={`${BASE}/api/stage/files/${f.path}`} download>{f.name}</Anchor></Table.Td>
                        <Table.Td><Text size="xs" c="dimmed">{(f.bytes / 1024).toFixed(0)} KB</Text></Table.Td>
                      </Table.Tr>
                    ))}
                  </Table.Tbody>
                </Table>
              </Card>
            ))}
          </Stack>
        </Tabs.Panel>

        <Tabs.Panel value="bom" pt="md">
          <Table withTableBorder striped>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>#</Table.Th><Table.Th>Qty</Table.Th><Table.Th>Part</Table.Th>
                <Table.Th>Material</Table.Th><Table.Th>Source</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {bom.map((r) => (
                <Table.Tr key={r.item}>
                  <Table.Td>{r.item}</Table.Td><Table.Td>{r.qty}</Table.Td><Table.Td>{r.part}</Table.Td>
                  <Table.Td>{r.material}</Table.Td><Table.Td>{r.source}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Tabs.Panel>

        <Tabs.Panel value="calibration" pt="md">
          <Card withBorder p="sm">
            <Text size="xs" c="dimmed" mb="xs">
              Procedure from <Code>docs/revb/kimble_thermistor_offset_calibration.md</Code>. Not yet performed.
            </Text>
            <Code block style={{ whiteSpace: 'pre-wrap' }}>{calibration}</Code>
          </Card>
        </Tabs.Panel>
      </Tabs>
    </Stack>
  );
}
