import type { ReactNode } from 'react';
import { Anchor, Badge, Button, Card, Divider, Group, SegmentedControl, Stack, Text, Title } from '@mantine/core';
import { openControl, type ControlPage } from '../../utils/embedded';
import { WINDOWS, clock, type Instrument } from './data';

export function PageHead({ title, subtitle, action, page, seconds, onSeconds, savedId, offline, finishedId, showView }: {
  title: string; subtitle: string; action: string; page: ControlPage; seconds: number; onSeconds: (s: number) => void; savedId: string | null; offline: boolean;
  finishedId: string | null; showView: (v: string) => void;
}) {
  return (
    <Group justify="space-between" align="flex-start">
      <div>
        <Title order={2}>{title}</Title>
        <Text c="dimmed" size="sm">{subtitle}</Text>
      </div>
      <Group gap="sm">
        {offline && <Badge color="red" data-testid="lab-offline">Dashboard server not responding</Badge>}
        {finishedId && <SegmentedControl size="xs" aria-label="Live or saved run" data-testid="lab-view" value={savedId ? 'saved' : 'live'} onChange={showView}
          data={[{ value: 'live', label: 'Live' }, { value: 'saved', label: `Saved run ${finishedId}` }]} />}
        {!savedId && <SegmentedControl size="xs" aria-label="Time window" data={WINDOWS} value={String(seconds)} onChange={(v) => onSeconds(Number(v))} />}
        <Button variant="default" onClick={() => openControl(page)}>{action} →</Button>
      </Group>
    </Group>
  );
}

/** The moment a link pointed at (`?at=`), so it is clear what the dashed line on the charts marks. */
export function LinkedMoment({ at, from, to }: { at: number | null; from: number; to: number }) {
  if (at === null) return null;
  const inside = at >= from && at <= to;
  return (
    <Text size="sm" c={inside ? undefined : 'orange'} data-testid="lab-linked-moment" data-inside={inside ? 'true' : 'false'}>
      Linked moment {clock(at)} ({new Date(at * 1000).toISOString().slice(0, 19)}Z){inside ? ' · dashed line on the charts' : ' · outside the time shown; choose a longer window or open the saved run'}
    </Text>
  );
}

export function Stat({ label, value, unit, note, id }: { label: string; value: string; unit?: string; note: string; id: string }) {
  return (
    <Card withBorder radius="md" p="md" data-testid={id}>
      <Text size="sm" fw={600} c="dimmed">{label}</Text>
      <Text fz={30} fw={700} lh={1.4}>{value} {unit && value !== '—' && <Text span size="sm" c="dimmed">{unit}</Text>}</Text>
      <Text size="xs" c="dimmed">{note}</Text>
    </Card>
  );
}

export function DeviceCard({ title, instrument, stale, rows, linkText, page, children }: {
  title: string; instrument: Instrument | undefined; stale: boolean; rows: [string, string][]; linkText: string; page: ControlPage; children?: ReactNode;
}) {
  const connected = !!instrument?.connected && !stale;
  return (
    <Card withBorder radius="md" p="md" h="100%">
      <Group justify="space-between" wrap="nowrap">
        <Title order={4}>{title}</Title>
        <Group gap={4} wrap="nowrap">
          {instrument?.simulated && <Badge color="violet" variant="light" data-testid="device-simulated">Simulated</Badge>}
          <Badge color={connected ? 'green' : instrument?.connected ? 'orange' : 'gray'} variant="light">
            {connected ? 'Connected' : instrument?.connected ? 'Stale' : 'Not connected'}
          </Badge>
        </Group>
      </Group>
      <Text size="sm" c="dimmed" mb="sm">{[instrument?.identity, instrument?.port].filter(Boolean).join(' · ') || 'No identity reported'}</Text>
      {children}
      <Stack gap={6}>
        {rows.map(([name, value]) => (
          <div key={name}>
            <Group justify="space-between" wrap="nowrap"><Text size="sm" c="dimmed">{name}</Text><Text size="sm" fw={600}>{value}</Text></Group>
            <Divider mt={6} />
          </div>
        ))}
      </Stack>
      <Anchor size="sm" fw={600} mt="sm" component="button" ta="left" onClick={() => openControl(page)}>{linkText} →</Anchor>
    </Card>
  );
}
