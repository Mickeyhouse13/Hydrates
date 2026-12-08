/** Saved samples of a Lab Controller run: every channel with its unit, source and the time it was read. */
import { Badge, Card, Group, ScrollArea, Stack, Table, Text } from '@mantine/core';
import type { PortalTelemetry } from '../../types/portal';

export function LabTelemetry({ t, rows }: { t: PortalTelemetry; rows: PortalTelemetry['samples'] }) {
  const units = t.channel_units ?? {};
  const channels = Object.keys(units).filter((c) => c !== 'pump_received_unix_s');
  const sourceOf = (c: string) => rows.find((r) => r.channels?.[c]?.source)?.channels?.[c]?.source ?? '';
  return (
    <Stack gap="xs" data-testid="lab-telemetry">
      <Group gap="xs">
        {Object.entries(t.instruments ?? {}).map(([name, i]) => (
          <Badge key={name} variant="outline" color="dark">{name}: {[i.identity, i.port].filter(Boolean).join(' · ') || 'not connected'}</Badge>
        ))}
      </Group>
      <Card withBorder p={0}>
        <ScrollArea h={320}>
          <Table striped stickyHeader fz="xs" data-testid="lab-telemetry-table" style={{ whiteSpace: 'nowrap' }}>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Since run start (s)</Table.Th>
                {channels.map((c) => <Table.Th key={c} title={sourceOf(c)}>{c} ({units[c]})<Text size="10px" c="dimmed">{sourceOf(c)}</Text></Table.Th>)}
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.map((r, i) => (
                <Table.Tr key={i}>
                  <Table.Td>{(r.t_run_s ?? r.t_s ?? 0).toFixed(1)}</Table.Td>
                  {channels.map((c) => {
                    const s = r.channels?.[c];
                    return (
                      <Table.Td key={c} title={s?.collected_utc ?? ''}>
                        {s?.value ?? '—'}{s && s.quality !== 'ok' ? ` (${s.quality})` : ''}
                        {s?.collected_utc && <Text size="10px" c="dimmed">{s.collected_utc.slice(11, 23)} UTC</Text>}
                      </Table.Td>
                    );
                  })}
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </ScrollArea>
      </Card>
    </Stack>
  );
}
