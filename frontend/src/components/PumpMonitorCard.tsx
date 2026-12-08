/** Read-only Harvard PHD ULTRA 4400 monitor. Shows the PUMP-REPORTED values; these are not an independent
 * measurement of flow through the capillary. Renders nothing when the run has no pump channels (e.g. SIMULATION). */
import { Badge, Card, Group, Stack, Text } from '@mantine/core';
import type { TelemetryFrame } from '../types';

const PUMP_STATES: Record<number, string> = { 0: 'idle', 1: 'infusing', 2: 'withdrawing', 3: 'stalled' };

export function PumpMonitorCard({ frame }: { frame: TelemetryFrame | null }) {
  const rate = frame?.values['pump_rate_h2o_ul_min'];
  if (!rate) return null;
  const vol = frame?.values['pump_volume_ul'];
  const st = frame?.values['pump_state_code'];
  const rx = rate.received_unix_s ?? null;
  const unavailable = rate.value === null || rate.quality === 'missing';
  const stale = rate.quality === 'stale';
  const code = st?.value;
  const state = code === null || code === undefined ? 'unknown' : (PUMP_STATES[code] ?? 'unknown');
  const num = (v: number | null | undefined, d: number) => (v === null || v === undefined || unavailable ? '—' : v.toFixed(d));
  return (
    <Card withBorder p="sm" data-testid="pump-card" data-stale={stale ? 'true' : 'false'} data-unavailable={unavailable ? 'true' : 'false'}>
      <Group justify="space-between" mb="xs">
        <Text fw={600} size="sm">Harvard PHD ULTRA 4400 (read-only)</Text>
        {unavailable ? <Badge color="gray">unavailable</Badge> : stale ? <Badge color="orange">stale</Badge> : <Badge color="green" variant="light">live</Badge>}
      </Group>
      <Group gap="xl" align="flex-start">
        <Stack gap={0}>
          <Text size="xs" c="dimmed">Harvard pump-reported water rate</Text>
          <Text size="lg" fw={700} data-testid="pump-rate">{num(rate.value, 3)} <Text span size="xs" c="dimmed">µL/min</Text></Text>
        </Stack>
        <Stack gap={0}>
          <Text size="xs" c="dimmed">Pump-reported volume</Text>
          <Text size="lg" fw={700} data-testid="pump-volume">{num(vol?.value, 3)} <Text span size="xs" c="dimmed">µL</Text></Text>
        </Stack>
        <Stack gap={0}>
          <Text size="xs" c="dimmed">Pump state</Text>
          <Text size="lg" fw={700} data-testid="pump-state">{unavailable ? '—' : state}</Text>
        </Stack>
        <Stack gap={0}>
          <Text size="xs" c="dimmed">Last update</Text>
          <Text size="sm" data-testid="pump-last-update">{rx ? new Date(rx * 1000).toLocaleTimeString() : '—'}</Text>
        </Stack>
      </Group>
      <Text size="xs" c="dimmed" mt="xs">
        Values reported by the pump itself, not an independent measurement of flow through the capillary. The pump is operated from its front panel.
      </Text>
    </Card>
  );
}
