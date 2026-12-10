/** Before recording: each Lab Controller channel as connected, receiving valid readings, and ready to record, with the channels
 * the selected protocol needs marked. Reads the same endpoints as the monitor pages; changes nothing. */
import { useEffect, useState } from 'react';
import { Alert, Badge, Group, Stack, Table, Text, Tooltip } from '@mantine/core';
import { IconCheck, IconMinus, IconX } from '@tabler/icons-react';
import { get } from '../../utils/api';
import type { Instruments, LabHistory } from '../lab/data';
import { readiness, type Row } from './readinessModel';

export const READINESS_POLL_MS = 2000;

function Mark({ ok, label, na = false }: { ok: boolean; label: string; na?: boolean }) {
  if (na) return <IconMinus size={16} color="var(--mantine-color-gray-5)" aria-label={`${label}: not applicable`} />;
  return ok ? <IconCheck size={16} color="var(--mantine-color-green-7)" aria-label={`${label}: yes`} />
    : <IconX size={16} color="var(--mantine-color-red-7)" aria-label={`${label}: no`} />;
}

const NEED: Record<Row['need'], { color: string; text: string }> = {
  required: { color: 'red', text: 'Required' }, used: { color: 'yellow', text: 'Used' }, not_used: { color: 'gray', text: 'Not used' },
};

export function ChannelReadiness({ templateId, sourceMode }: { templateId: string; sourceMode: string | null }) {
  const [history, setHistory] = useState<LabHistory | null>(null);
  const [instruments, setInstruments] = useState<Instruments | null>(null);
  const [offline, setOffline] = useState(false);
  useEffect(() => {
    let alive = true;
    const read = () => Promise.all([get<LabHistory>('/api/lab/history', { seconds: 60, max_points: 50 }), get<{ instruments: Instruments }>('/api/lab/instruments')])
      .then(([h, i]) => { if (alive) { setHistory(h); setInstruments(i.instruments); setOffline(false); } })
      .catch(() => { if (alive) setOffline(true); });
    void read();
    const t = setInterval(() => void read(), READINESS_POLL_MS);
    return () => { alive = false; clearInterval(t); };
  }, []);
  const r = readiness(templateId, offline ? null : history, offline ? null : instruments, sourceMode);
  return (
    <Stack gap="xs" data-testid="channel-readiness" data-ready={r.ready}>
      <Group gap="xs">
        <Text size="sm" fw={600}>Channels for protocol {templateId}</Text>
        <Badge color={r.ready ? 'green' : 'red'} variant="light" data-testid="channel-readiness-verdict">
          {r.ready ? 'Ready to record' : 'Not ready to record'}
        </Badge>
        {r.simulated && <Badge color="yellow" variant="light" data-testid="channel-readiness-simulated">Simulated instruments</Badge>}
      </Group>
      {offline && <Text size="xs" c="red">Lab Controller readings could not be read from the app server.</Text>}
      {r.missingRequired.length > 0 && (
        <Alert color="red" variant="light" p="xs" data-testid="channel-readiness-missing">
          Missing for protocol {templateId}: {r.missingRequired.join(', ')}.
        </Alert>
      )}
      {r.missingUsed.length > 0 && (
        <Text size="xs" c="orange.8" data-testid="channel-readiness-used-missing">Also used by protocol {templateId}, not available: {r.missingUsed.join(', ')}.</Text>
      )}
      <Table fz="xs" withRowBorders verticalSpacing={4}>
        <Table.Thead>
          <Table.Tr><Table.Th>Channel</Table.Th><Table.Th>Protocol {templateId}</Table.Th><Table.Th>Connected</Table.Th><Table.Th>Valid readings</Table.Th><Table.Th>Ready to record</Table.Th></Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {r.rows.map((row) => (
            <Table.Tr key={row.def.label} data-testid={`ready-${row.def.channel ?? 'pressure'}`} data-need={row.need} data-ready={row.ready} data-blocking={row.blocking}>
              <Table.Td>
                <Text size="xs" fw={row.blocking ? 600 : 400}>{row.def.label}{row.simulated ? ' (SIM)' : ''}</Text>
                {row.note && row.need !== 'not_used' && <Text size="xs" c={row.blocking ? 'red' : 'dimmed'}>{row.note}</Text>}
              </Table.Td>
              <Table.Td><Tooltip label={row.why || 'Not used by this protocol'} multiline w={260}><Badge size="xs" variant="light" color={NEED[row.need].color}>{NEED[row.need].text}</Badge></Tooltip></Table.Td>
              <Table.Td><Mark ok={!!row.connected} label="Connected" na={row.connected === null} /></Table.Td>
              <Table.Td><Mark ok={row.valid} label="Valid readings" na={row.connected === null} /></Table.Td>
              <Table.Td><Mark ok={row.ready} label="Ready to record" na={row.connected === null} /></Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Stack>
  );
}
