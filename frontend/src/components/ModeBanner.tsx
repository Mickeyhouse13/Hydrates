/** Persistent mode banner shown on every page. */
import { Badge, Group, Text } from '@mantine/core';
import type { Mode } from '../types';

const COLORS: Record<Mode, string> = {
  SIMULATION: 'yellow',
  REPLAY: 'blue',
  LIVE: 'green',
};

const LABELS: Record<Mode, string> = {
  SIMULATION: 'SIMULATION — Generated signals, no hardware',
  REPLAY: 'REPLAY — Playing recorded dataset',
  LIVE: 'LIVE — Instrument data (verify connections)',
};

export function ModeBanner({ mode, connected }: { mode: Mode; connected: boolean }) {
  return (
    <Group
      justify="space-between"
      px="md"
      py={4}
      style={{
        background: `var(--mantine-color-${connected ? COLORS[mode] : "red"}-1)`,
        borderBottom: `2px solid var(--mantine-color-${connected ? COLORS[mode] : "red"}-5)`,
      }}
    >
      <Group gap="xs">
        <Badge color={connected ? COLORS[mode] : "red"} variant="filled" size="sm">
          {connected ? mode : "OFFLINE"}
        </Badge>
        <Text size="xs" c="dimmed">
          {connected ? LABELS[mode] : "No telemetry backend connected — experiment recording and protocols require the authorized lab service"}
        </Text>
      </Group>
      <Badge
        color={connected ? 'green' : 'red'}
        variant="dot"
        size="sm"
      >
        {connected ? 'WebSocket connected' : 'Disconnected'}
      </Badge>
    </Group>
  );
}
