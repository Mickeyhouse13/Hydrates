/** Persistent full-width status strip shown on every page.
 *
 * Left: the ACTIVE SOURCE and whether data is actually available from it.
 * Right: the TRANSPORT (WebSocket) state. The two are independent: a connected socket does not mean samples
 * are arriving, and a loaded CSV is available while the socket is down.
 *
 * Without the `source` prop the strip falls back to the original app-mode banner. */
import { Badge, Group, Text } from '@mantine/core';
import type { Mode } from '../types';
import type { SourceMode, SourceStatus, Transport } from '../types/setup';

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

export interface SourceStrip {
  status: SourceStatus;
  mode: SourceMode | null;
  revision: number | null;
  filename: string | null;
  sampleCount: number;
}

const STATUS_TEXT: Record<SourceStatus, { text: string; color: string }> = {
  'no-source': { text: 'no data', color: 'gray' },
  loading: { text: 'loading…', color: 'gray' },
  receiving: { text: 'receiving samples', color: 'green' },
  waiting: { text: 'no samples arriving', color: 'orange' },
  stalled: { text: 'stream stalled', color: 'red' },
  loaded: { text: 'loaded', color: 'green' },
  error: { text: 'source error', color: 'red' },
};

const TRANSPORT: Record<Transport, { text: string; color: string }> = {
  connecting: { text: 'CONNECTING', color: 'yellow' },
  connected: { text: 'CONNECTED', color: 'green' },
  disconnected: { text: 'DISCONNECTED', color: 'red' },
};

function SourceStrip({ mode, source, transport }: { mode: Mode; source: SourceStrip; transport: Transport }) {
  const st = STATUS_TEXT[source.status];
  const t = TRANSPORT[transport];
  const tint = source.mode === 'CSV_IMPORT' ? 'blue' : source.mode === 'SIMULATION' ? 'yellow' : 'gray';
  return (
    <Group
      justify="space-between"
      wrap="wrap"
      px="md"
      py={4}
      data-testid="status-strip"
      style={{
        background: `var(--mantine-color-${tint}-1)`,
        borderBottom: `2px solid var(--mantine-color-${tint}-5)`,
      }}
    >
      <Group gap="xs" aria-label="Active data source">
        {source.mode === null && <Badge color="gray" variant="filled" size="sm">NO SOURCE</Badge>}
        {source.mode === 'SIMULATION' && <Badge color="yellow" variant="filled" size="sm">SIMULATION</Badge>}
        {source.mode === 'CSV_IMPORT' && <Badge color="blue" variant="filled" size="sm">IMPORTED DATA</Badge>}
        {source.mode === 'LAB_CONTROLLER' && <Badge color="green" variant="filled" size="sm">LAB CONTROLLER</Badge>}
        <Text size="xs" c="dimmed">
          {source.mode === null && 'Configure a source in Instrument Setup'}
          {source.mode === 'SIMULATION' && 'Generated signals, no hardware'}
          {source.mode === 'LAB_CONTROLLER' && 'Instrument readbacks from the desktop controller'}
          {source.mode === 'CSV_IMPORT' && (source.filename || 'CSV file')}
          {source.revision !== null && ` · revision ${source.revision}`}
        </Text>
        {source.mode !== null && (
          <Badge color={st.color} variant="light" size="sm" data-testid="source-status">
            {st.text}{source.status === 'loaded' ? ` · ${source.sampleCount} samples` : ''}
          </Badge>
        )}
        {mode !== 'SIMULATION' && <Badge color={COLORS[mode]} variant="outline" size="sm">APP MODE {mode}</Badge>}
      </Group>
      <Badge color={t.color} variant="dot" size="sm" data-testid="transport-status" aria-label={`Connection ${t.text.toLowerCase()}`}>
        {t.text}
      </Badge>
    </Group>
  );
}

/** Home mode: nothing is connected, so there is no source or stream to report. */
export function HomeBanner() {
  return (
    <Group gap="xs" px="md" py={4} data-testid="home-banner" style={{ background: 'var(--mantine-color-blue-0)', borderBottom: '2px solid var(--mantine-color-blue-5)' }}>
      <Badge color="blue" variant="filled" size="sm">HOME WORKSPACE</Badge>
      <Text size="xs" c="dimmed">Saved runs only. No instrument is connected, and nothing here reaches the lab record.</Text>
    </Group>
  );
}

export function ModeBanner({ mode, connected, source, transport }: {
  mode: Mode; connected: boolean; source?: SourceStrip; transport?: Transport;
}) {
  if (source) return <SourceStrip mode={mode} source={source} transport={transport ?? (connected ? 'connected' : 'disconnected')} />;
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
