/** Two separate answers for one run: is it ready to record (the pre-run checklist), and is it ready for quantitative
 *  analysis (its study plan's requirements against what it actually recorded). A run can be recorded without being usable
 *  in a comparison; each unmet requirement says why. Fetched on its own, because it reads the run's saved samples. */
import { useEffect, useState } from 'react';
import { Badge, Card, Group, List, Loader, Stack, Text, ThemeIcon, Title } from '@mantine/core';
import { IconCheck, IconClock, IconX } from '@tabler/icons-react';
import { get } from '../../utils/api';
import type { LabRun } from '../../types/runControl';
import type { ReadinessState, RunReadiness } from '../../types/study';

const ICON: Record<ReadinessState, { color: string; icon: React.ReactNode; text: string }> = {
  ok: { color: 'green', icon: <IconCheck size={12} />, text: 'met' },
  pending: { color: 'gray', icon: <IconClock size={12} />, text: 'not yet known' },
  missing: { color: 'red', icon: <IconX size={12} />, text: 'not met' },
};

export function RunReadinessCard({ run }: { run: LabRun }) {
  const [r, setR] = useState<RunReadiness | null>(null);
  const [error, setError] = useState<string | null>(null);
  const checklistKey = run.checklist.map((i) => (i.ok ? 1 : 0)).join('');
  useEffect(() => {
    let alive = true;
    get<RunReadiness>(`/api/lab-runs/${run.run_id}/readiness`)
      .then((d) => {
        if (!alive) return;
        if (!d?.record || !Array.isArray(d?.analysis?.items)) { setError('unexpected reply from the server'); return; }
        setR(d); setError(null);
      })
      .catch((e: Error) => { if (alive) setError(e.message); });
    return () => { alive = false; };
  }, [run.run_id, run.status, run.events.length, checklistKey]);

  return (
    <Card withBorder aria-labelledby="h-readiness" data-testid="run-readiness">
      <Title order={4} id="h-readiness" mb="xs">Readiness</Title>
      {!r && !error && <Group gap="xs"><Loader size="xs" /><Text size="sm">Checking…</Text></Group>}
      {error && <Text size="sm" c="red">Readiness could not be read: {error}</Text>}
      {r && (
        <Stack gap="sm">
          <Group justify="space-between" wrap="nowrap">
            <Text size="sm" fw={600}>Ready to record</Text>
            <Badge color={r.record.ready ? 'green' : 'orange'} data-testid="ready-record">
              {r.record.recorded ? 'recorded' : r.record.ready ? 'yes' : 'not yet'}
            </Badge>
          </Group>
          {r.record.reason && <Text size="xs" c="dimmed">{r.record.reason}</Text>}
          <Group justify="space-between" wrap="nowrap">
            <Text size="sm" fw={600}>Ready for quantitative analysis</Text>
            <Badge color={r.analysis.ready ? 'green' : 'gray'} data-testid="ready-analysis">{r.analysis.ready ? 'yes' : 'not yet'}</Badge>
          </Group>
          <List spacing={4} size="xs" data-testid="analysis-items">
            {r.analysis.items.map((i) => (
              <List.Item key={i.id} data-state={i.state} data-testid={`ready-item-${i.id}`}
                icon={<ThemeIcon size={16} radius="xl" color={ICON[i.state].color} variant="light" aria-label={ICON[i.state].text}>{ICON[i.state].icon}</ThemeIcon>}>
                <Text size="xs" span>{i.label}</Text>
                {i.reason && <Text size="xs" c="dimmed" span>: {i.reason}</Text>}
              </List.Item>
            ))}
          </List>
          <Text size="xs" c="dimmed">
            Recording never waits on this: a run that is not ready is still saved and can be reviewed in the Portal.
          </Text>
        </Stack>
      )}
    </Card>
  );
}
