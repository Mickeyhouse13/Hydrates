/** Displays a single sensor value with provenance colour coding. */
import { Badge, Group, Stack, Text, Tooltip } from '@mantine/core';
import type { ChannelDef, Sample } from '../types';
import { CHANNEL_UNITS } from '../constants/channels';

const KIND_COLOR: Record<string, string> = {
  measured: 'green',
  simulated: 'yellow',
  estimated: 'orange',
  inferred: 'grape',
};

interface Props {
  sample: Sample | null;
  channel?: ChannelDef;
  label?: string;
  precision?: number;
}

export function SampleDisplay({ sample, channel, label, precision = 2 }: Props) {
  const lbl = label || channel?.label || sample?.channel || '?';
  const unit = channel?.unit || (sample ? CHANNEL_UNITS[sample.channel] : '') || '';

  if (!sample || sample.quality === 'missing' || sample.quality === 'unsupported' || sample.value === null) {
    return (
      <Stack gap={0}>
        <Text size="xs" c="dimmed">{lbl}</Text>
        <Text size="lg" fw={700} c="dimmed">— {unit}</Text>
        <Badge size="xs" color="gray">{sample?.quality === 'unsupported' ? 'unsupported' : 'missing'}</Badge>
      </Stack>
    );
  }

  return (
    <Stack gap={0}>
      <Text size="xs" c="dimmed">{lbl}</Text>
      <Group gap={4} align="baseline">
        <Text size="lg" fw={700}>
          {sample.value.toFixed(precision)}
        </Text>
        <Text size="xs" c="dimmed">{unit}</Text>
        {sample.quality === 'stale' && <Text size="xs">⏳</Text>}
      </Group>
      <Tooltip label={`${sample.kind} from ${sample.source}`}>
        <Badge size="xs" color={KIND_COLOR[sample.kind] || 'gray'} variant="light">
          {sample.kind}
        </Badge>
      </Tooltip>
    </Stack>
  );
}
