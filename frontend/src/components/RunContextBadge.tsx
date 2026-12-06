/** One-line run context shown on Overview and P-T Trajectory: the same canonical run id and bound source revision. */
import { Anchor, Badge, Group, Switch, Text } from '@mantine/core';
import { Link } from 'react-router-dom';
import type { LabRun } from '../types/runControl';

const COLOR: Record<string, string> = { not_started: 'gray', running: 'green', paused: 'orange', ended: 'blue', interrupted: 'red' };

interface BadgeProps {
  run: LabRun | null;
  /** When given, shows the "limit to this run's window" switch (only once the run has started). */
  windowed?: boolean;
  onWindowedChange?: (v: boolean) => void;
}

export function RunContextBadge({ run, windowed, onWindowedChange }: BadgeProps) {
  if (!run) {
    return (
      <Group gap="xs" data-testid="run-context">
        <Badge color="gray" variant="light">NO RUN</Badge>
        <Text size="xs" c="dimmed">No run selected. <Anchor component={Link} to="/protocols" size="xs">Open Protocols &amp; Run Control</Anchor></Text>
      </Group>
    );
  }
  return (
    <Group gap="xs" data-testid="run-context">
      <Badge color="dark" variant="outline">Run {run.run_id}</Badge>
      <Badge color={COLOR[run.status]} variant="light" data-testid="run-context-status">{run.status.replace('_', ' ')}</Badge>
      <Text size="xs" c="dimmed">
        {run.name} · {run.source.label} · source revision {run.source.bound_revision}
        {run.source.mismatch ? ` (active revision is ${run.source.active_revision ?? 'none'})` : ''}
      </Text>
      <Anchor component={Link} to="/protocols" size="xs">Run control</Anchor>
      {onWindowedChange && run.started_utc && (
        <Switch size="xs" label="Only this run's data" checked={!!windowed} data-testid="run-window-toggle"
          onChange={(e) => onWindowedChange(e.currentTarget.checked)} />
      )}
    </Group>
  );
}
