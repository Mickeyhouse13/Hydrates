/** Whether this run's SAVED front fit counts as a front propagation rate, by the same backend rule used in Run Review, the cohorts and
 *  the exports (analysis_eligibility). It always judges the newest saved fit, and says which one that is. */
import { useEffect, useState } from 'react';
import { Alert, Anchor, Badge, Card, Group, Text, Title } from '@mantine/core';
import { Link } from 'react-router-dom';
import { portalApi } from '../../utils/portalApi';
import type { EligibilityItem } from '../../types/eligibility';

const LOOK = { eligible: ['green', 'eligible'], not_eligible: ['red', 'not eligible'], needs_review: ['orange', 'needs review'] } as const;

interface Props { runKey: string; refresh: number; /** the saved analysis on screen; null while the inputs are not saved */ shownId: number | null }

export function FrontEligibility({ runKey, refresh, shownId }: Props) {
  const sig = `${runKey}|${refresh}`;
  const [got, setGot] = useState<{ sig: string; item: EligibilityItem | null; rule: string; error: string | null } | null>(null);
  useEffect(() => {
    let alive = true;
    void portalApi.eligibility(runKey).then((r) => {
      if (!alive) return;
      const item = r.ok && Array.isArray(r.data?.analyses) ? r.data.analyses.find((a) => a.analysis === 'front_propagation_rate') ?? null : null;
      setGot({ sig, item, rule: r.ok ? r.data?.rule_version ?? '' : '', error: item ? null : r.ok ? 'unexpected reply from the server' : r.error.error });
    });
    return () => { alive = false; };
  }, [runKey, sig]);
  const cur = got?.sig === sig ? got : null;
  if (!cur) return null;
  const it = cur.item;
  const [color, text] = it ? LOOK[it.status] ?? LOOK.not_eligible : ['gray', ''];
  return (
    <Card withBorder p="sm" mt="sm" data-testid="ra-eligibility" data-status={it?.status}>
      <Group justify="space-between" mb={4}>
        <Title order={6}>Counts as a front propagation rate?</Title>
        {it && <Badge color={color} variant="light" data-testid="ra-eligibility-status">{text}</Badge>}
      </Group>
      {cur.error && <Alert color="red" variant="light" p="xs">Eligibility could not be computed ({cur.error}).</Alert>}
      {it?.reasons.map((r) => <Text key={r.code + r.text} size="xs" c="red.8" data-testid="ra-eligibility-reason"><Text span ff="monospace" size="xs" c="dimmed">{r.code}</Text> {r.text}</Text>)}
      {it && (
        <Text size="xs" c="dimmed" data-testid="ra-eligibility-basis">
          {it.analysis_id ? `Judged on saved analysis #${it.analysis_id}, the newest saved fit.` : 'No fit is saved yet, so there is nothing to judge.'}
          {it.analysis_id && shownId !== it.analysis_id ? ' That is not what is shown above.' : ''} Rule {cur.rule}.{' '}
          <Anchor component={Link} size="xs" to={`/experiments/${encodeURIComponent(runKey)}?tab=review`}>Open Run Review</Anchor>
        </Text>
      )}
    </Card>
  );
}
