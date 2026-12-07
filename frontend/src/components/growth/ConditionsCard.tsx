/** The conditions during a saved front-propagation fit: the chart window it covers, measured pressure and temperature, flow read-backs,
 *  telemetry coverage and, only when the pressure basis and equilibrium reference are established, subcooling with its temperature basis. */
import { Link } from 'react-router-dom';
import { Alert, Badge, Card, Group, Stack, Table, Text, Title } from '@mantine/core';
import type { ConditionStats, FrontConditions } from '../../types/portal';

const f = (v: number | null | undefined, d = 2) => (v === null || v === undefined ? '—' : v.toFixed(d));
const range = (s: ConditionStats | undefined | null, d = 2) => (s ? `${f(s.mean, d)} ${s.unit} (${f(s.min, d)} to ${f(s.max, d)}, n=${s.n})` : '—');

export function ConditionsCard({ c }: { c: FrontConditions | null }) {
  if (!c) return null;
  const sub = c.subcooling;
  return (
    <Card withBorder p="sm" mt="sm" data-testid="ra-conditions">
      <Group justify="space-between" mb={4}>
        <Title order={6}>Conditions during the fit interval</Title>
        {c.window.available && c.window.chart_link
          ? <Link to={c.window.chart_link} data-testid="ra-open-chart" style={{ fontSize: 12 }}>Open this window in Thermal &amp; Pressure</Link>
          : <Badge color="gray" variant="light" data-testid="ra-no-chart-link">no chart link: frames not aligned to the run</Badge>}
      </Group>
      {!c.available && (
        <Alert color="gray" variant="light" data-testid="ra-conditions-unavailable">
          <Stack gap={2}>{c.reasons.map((r, i) => <Text key={i} size="xs">{r}</Text>)}</Stack>
        </Alert>
      )}
      {c.available && (
        <Table fz="xs" withRowBorders={false} data-testid="ra-conditions-table">
          <Table.Tbody>
            <Table.Tr><Table.Th w={150}>Window</Table.Th><Table.Td>{f(c.window.duration_s, 1)} s on the run's {c.window.basis === 'timestamp' ? 'timestamp' : 'elapsed-time'} axis (frames {c.window.frame_ids?.length ?? 0})</Table.Td></Table.Tr>
            <Table.Tr><Table.Th>Pressure</Table.Th><Table.Td data-testid="ra-cond-pressure">{range(c.pressure)} · basis {c.pressure_basis}</Table.Td></Table.Tr>
            <Table.Tr><Table.Th>Temperature</Table.Th><Table.Td data-testid="ra-cond-temp">{range(c.temperature)} · {c.temperature?.label}{c.temperature?.kinds.length ? ` · ${c.temperature.kinds.join(', ')}` : ''}</Table.Td></Table.Tr>
            <Table.Tr><Table.Th>Flow read-backs</Table.Th><Table.Td data-testid="ra-cond-flow">{c.flow?.available
              ? [c.flow.water && `water ${range(c.flow.water, 3)}`, c.flow.methane && `methane ${range(c.flow.methane, 3)}`].filter(Boolean).join(' · ')
              : c.flow?.reason ?? '—'}</Table.Td></Table.Tr>
            <Table.Tr><Table.Th>Telemetry coverage</Table.Th><Table.Td data-testid="ra-cond-coverage">
              <Badge size="xs" color={c.coverage?.status === 'full' ? 'green' : c.coverage?.status === 'partial' ? 'yellow' : 'red'} variant="light" mr={6}>{c.coverage?.status}</Badge>
              {c.coverage?.n_samples} samples · {f((c.coverage?.fraction ?? 0) * 100, 0)} % of the window · longest gap {f(c.coverage?.max_gap_s, 1)} s · edge gaps {f(c.coverage?.start_gap_s, 1)} / {f(c.coverage?.end_gap_s, 1)} s</Table.Td></Table.Tr>
            <Table.Tr><Table.Th>Subcooling</Table.Th><Table.Td data-testid="ra-cond-subcooling">
              {sub?.available ? (
                <Stack gap={2}>
                  <Text size="xs">{f(sub.fluid_estimate?.mean_k)} ± {f(sub.fluid_estimate?.spread_k)} K — {sub.fluid_estimate?.label}</Text>
                  <Text size="xs">{f(sub.rail?.mean_k)} ± {f(sub.rail?.spread_k)} K — {sub.rail?.label}</Text>
                  <Text size="xs" c="dimmed">{sub.equilibrium_reference}. {sub.note}</Text>
                </Stack>
              ) : <Text size="xs" c="dimmed">Not calculated: {(sub?.reasons ?? ['no data']).join(' ')}</Text>}
            </Table.Td></Table.Tr>
          </Table.Tbody>
        </Table>
      )}
    </Card>
  );
}
