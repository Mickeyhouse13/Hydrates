/** Experimental Portal — review, annotate and export a run. The list and the detail views share this one route
 * (/experiments and /experiments/:key); every detail view has a URL that can be reopened directly. */
import { useCallback, useEffect, useState } from 'react';
import { Alert, Grid, Group, Stack, Text, Title } from '@mantine/core';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { RunList } from '../components/portal/RunList';
import { RunDetail } from '../components/portal/RunDetail';
import { OnsetComparison } from '../components/portal/OnsetComparison';
import type { PortalRow } from '../types/portal';

export function Experiments() {
  const { key } = useParams<{ key: string }>();
  const [params] = useSearchParams();
  const highlight = params.get('highlight');
  const navigate = useNavigate();
  const [rows, setRows] = useState<PortalRow[] | null>(null);
  const [refresh, setRefresh] = useState(0);
  const onRows = useCallback((r: PortalRow[] | null) => setRows(r), []);

  // ?highlight=<experiment_id> (existing link format) opens that record's detail view
  useEffect(() => {
    if (!highlight || key || rows === null) return;
    const row = rows.find((r) => r.experiment_id === highlight);
    if (row) navigate(`/experiments/${row.key}`, { replace: true });
  }, [highlight, key, rows, navigate]);

  const highlightMissing = !!highlight && !key && rows !== null && !rows.some((r) => r.experiment_id === highlight);

  return (
    <Stack gap="md">
      <Group justify="space-between">
        <Title order={3}>Experiments</Title>
        <Text size="xs" c="dimmed">Experimental Portal — review, annotate and export a run. It never commands an instrument.</Text>
      </Group>
      {highlightMissing && !key && (
        <Alert color="yellow" variant="light" data-testid="highlight-missing">No record matches experiment {highlight}.</Alert>
      )}
      <Grid>
        <Grid.Col span={{ base: 12, md: key ? 4 : 12 }} visibleFrom={key ? 'md' : undefined}>
          <RunList selectedKey={key ?? null} highlight={highlight} onRows={onRows} refreshToken={refresh} />
        </Grid.Col>
        {key && (
          <Grid.Col span={{ base: 12, md: 8 }}>
            <RunDetail recKey={key} onChanged={() => setRefresh((n) => n + 1)} />
          </Grid.Col>
        )}
      </Grid>
      {!key && <OnsetComparison />}
    </Stack>
  );
}
