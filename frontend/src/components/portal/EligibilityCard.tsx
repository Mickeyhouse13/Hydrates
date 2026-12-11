/** Which analyses this run qualifies for, and for each one it does not, exactly why. Nothing is dropped silently: a run with
 *  missing reactor pressure or unusable evidence is listed here with the reason. Read-only. */
import { useEffect, useState } from 'react';
import { Alert, Badge, Card, Group, Stack, Table, Text, Title } from '@mantine/core';
import { portalApi } from '../../utils/portalApi';
import type { Eligibility } from '../../types/eligibility';

export function EligibilityCard({ recKey, refresh = 0 }: { recKey: string; refresh?: number }) {
  const [got, setGot] = useState<{ key: string; data: Eligibility | null; error: string | null } | null>(null);
  const sig = `${recKey}|${refresh}`;
  useEffect(() => {
    let alive = true;
    void portalApi.eligibility(recKey).then((r) => { if (!alive) return;
      const ok = r.ok && Array.isArray(r.data?.analyses);
      setGot({ key: sig, data: ok ? r.data : null, error: ok ? null : r.ok ? 'unexpected reply from the server' : r.error.error }); });
    return () => { alive = false; };
  }, [recKey, sig]);
  const cur = got && got.key === sig ? got : null;
  const e = cur?.data;
  return (
    <Card withBorder p="sm" data-testid="eligibility">
      <Group justify="space-between" mb={4}>
        <Title order={6}>Analysis eligibility</Title>
        {e && <Badge variant="light" color={e.not_eligible.length ? 'yellow' : 'green'} data-testid="eligibility-count">
          qualifies for {e.eligible.length} of {e.analyses.length}</Badge>}
      </Group>
      {cur?.error && <Alert color="red" variant="light">Eligibility could not be computed ({cur.error}).</Alert>}
      {e && <EligibilityTable e={e} />}
    </Card>
  );
}

/** The eligibility list itself, for a run in this app or one reopened from a package. */
export function EligibilityTable({ e }: { e: Eligibility }) {
  return (
        <Stack gap={4}>
          <Table fz="xs" verticalSpacing={3}>
            <Table.Tbody>
              {e.analyses.map((a) => (
                <Table.Tr key={a.analysis} data-testid="eligibility-row" data-analysis={a.analysis} data-eligible={a.eligible ? 'yes' : 'no'}>
                  <Table.Td w={24}><Badge size="xs" circle color={a.eligible ? 'green' : 'red'} aria-label={a.eligible ? 'eligible' : 'not eligible'}>{a.eligible ? '✓' : '✕'}</Badge></Table.Td>
                  <Table.Td><Text size="xs" fw={600}>{a.label}</Text>
                    {a.eligible
                      ? [...(a.notes ?? []), ...(a.analysis === 'planning_estimate' && a.basis === 'declared' ? ['declared pressure: planning only, never a measurement'] : [])]
                        .map((n) => <Text key={n} size="xs" c="dimmed">{n}</Text>)
                      : a.reasons.map((r) => <Text key={r} size="xs" c="red.8" data-testid="eligibility-reason">{r}</Text>)}
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
          <Text size="xs" c="dimmed">
            Evidence: {e.evidence.usable_spectra} of {e.evidence.spectra} spectra and {e.evidence.usable_frames} of {e.evidence.frames} frames usable
            {e.evidence.unreadable_spectra.length ? ` · ${e.evidence.unreadable_spectra.length} unreadable` : ''}
            {e.evidence.spectra_without_time.length + e.evidence.frames_without_time.length ? ` · ${e.evidence.spectra_without_time.length + e.evidence.frames_without_time.length} without acquisition time` : ''}.
            ISCO pump pressure is never used as reactor pressure.
          </Text>
        </Stack>
  );
}
