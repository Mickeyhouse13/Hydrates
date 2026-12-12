import { useCallback, useEffect, useState } from 'react';
import { Alert, Anchor, Badge, Button, Card, Group, Loader, Stack, Tabs, Text, Title } from '@mantine/core';
import { IconDownload } from '@tabler/icons-react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { monitorLink } from '../../utils/monitor';
import { portalApi } from '../../utils/portalApi';
import type { PortalRecord } from '../../types/portal';
import { StageThermalTab } from './StageThermalTab';
import { SummaryTab } from './SummaryTab';
import { TelemetryTab } from './TelemetryTab';
import { EvidenceTab } from './EvidenceTab';
import { LogNotesTab } from './LogNotesTab';
import { RunReviewTab } from './RunReviewTab';
import { SOURCE_COLOR, STATUS_COLOR } from './format';

const TABS = ['summary', 'review', 'telemetry', 'evidence', 'thermal', 'log'] as const;
const RECORD_REFRESH_MS = 5000;
type Tab = typeof TABS[number];

export function RunDetail({ recKey, onChanged }: { recKey: string; onChanged?: () => void }) {
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const [rec, setRec] = useState<PortalRecord | null>(null);
  const [error, setError] = useState<{ status: number; message: string } | null>(null);
  const [version, setVersion] = useState(0);
  const tab: Tab = (TABS as readonly string[]).includes(params.get('tab') ?? '') ? (params.get('tab') as Tab) : 'summary';

  const recording = ['running', 'paused', 'recording'].includes(rec?.header.status ?? '');

  useEffect(() => {
    let alive = true;
    portalApi.record(recKey).then((r) => {
      if (!alive) return;
      if (r.ok) {
        setRec(r.data.record); setError(null);
        // one canonical address per run: an experiment-id link resolves to the run id
        if (r.data.record.run_id && r.data.record.run_id !== recKey) navigate(`/experiments/${r.data.record.run_id}${window.location.search}`, { replace: true });
      } else setError({ status: r.status, message: r.error.error });
    });
    return () => { alive = false; };
  }, [recKey, navigate]);

  // While the run records, re-read its header so a pause, finish or interruption shows without a reload.
  useEffect(() => {
    if (!recording) return;
    let alive = true;
    const id = setInterval(() => {
      void portalApi.record(recKey).then((r) => { if (alive && r.ok) setRec(r.data.record); });
    }, RECORD_REFRESH_MS);
    return () => { alive = false; clearInterval(id); };
  }, [recKey, recording]);

  const changed = useCallback((r: PortalRecord) => { setRec(r); setVersion((v) => v + 1); onChanged?.(); }, [onChanged]);

  if (error) {
    return (
      <Alert color={error.status === 404 ? 'yellow' : 'red'} variant="light" title={error.status === 404 ? 'Record not found' : 'Could not load this record'} data-testid="detail-error">
        {error.message} <Anchor component={Link} to="/experiments" size="sm">Back to all runs</Anchor>
      </Alert>
    );
  }
  if (!rec || (rec.run_id && rec.run_id !== recKey && rec.experiment_id !== recKey && rec.serial !== recKey)) {
    return <Group gap="xs"><Loader size="sm" /><Text size="sm" c="dimmed" data-testid="detail-loading">Loading the record…</Text></Group>;
  }
  const status = rec.header.status;
  return (
    <Stack gap="md" data-testid="run-detail">
      <Anchor component={Link} to="/experiments" size="sm" hiddenFrom="md">← All runs</Anchor>
      <Card withBorder p="md" data-testid="run-header">
        <Group justify="space-between" align="flex-start" wrap="wrap">
          <Stack gap={4} style={{ minWidth: 0 }}>
            <Title order={3} style={{ wordBreak: 'break-word' }} data-testid="portal-title">{rec.title ?? '(untitled)'}</Title>
            <Group gap="xs">
              <Badge size="lg" color="dark" variant="outline" data-testid="portal-run-id">{rec.run_id ? `Run ${rec.run_id}` : 'No run ID (legacy record)'}</Badge>
              {rec.serial && <Badge size="lg" color="dark" variant="light" ff="monospace" tt="none" data-testid="portal-run-serial">{rec.serial}</Badge>}
              <Text size="xs" c="dimmed" data-testid="portal-experiment-id">Experiment {rec.experiment_id ?? '—'}</Text>
            </Group>
            <Group gap="xs">
              <Badge color={SOURCE_COLOR[rec.header.source_mode ?? ''] ?? 'gray'} variant="light" data-testid="portal-source">{rec.header.source_label ?? 'Source unknown'}</Badge>
              <Badge variant="outline" color="gray" data-testid="portal-revision">{rec.header.bound_revision !== null ? `Setup revision ${rec.header.bound_revision}` : 'No bound setup revision'}</Badge>
              {status && <Badge color={STATUS_COLOR[status] ?? 'gray'} data-testid="portal-status">{status.replace('_', ' ')}</Badge>}
              {rec.review.needs_review && <Badge color="orange" variant="filled" data-testid="portal-needs-review">Needs review</Badge>}
            </Group>
          </Stack>
          <Stack gap="xs" align="flex-end">
          <Button component="a" href={portalApi.packageUrl(rec.key)} leftSection={<IconDownload size={16} />} variant="light" data-testid="download-package">
            Download run package
          </Button>
          <Group gap="sm" data-testid="open-monitoring">
            <Text size="xs" c="dimmed">Open in</Text>
            <Anchor component={Link} to={monitorLink('/', { run: rec.key })} size="xs" data-testid="open-overview">Overview</Anchor>
            <Anchor component={Link} to={monitorLink('/pt-trajectory', { run: rec.key })} size="xs" data-testid="open-pt">P-T Trajectory</Anchor>
            <Anchor component={Link} to={monitorLink('/thermal', { run: rec.key })} size="xs" data-testid="open-thermal">Thermal &amp; Pressure</Anchor>
          </Group>
          </Stack>
        </Group>
      </Card>
      <Tabs value={tab} onChange={(v) => { const p = new URLSearchParams(params); p.set('tab', v ?? 'summary'); setParams(p, { replace: true }); }} keepMounted={false}>
        <Tabs.List>
          <Tabs.Tab value="summary" data-testid="tab-summary">Summary</Tabs.Tab>
          <Tabs.Tab value="review" data-testid="tab-review">Run Review</Tabs.Tab>
          <Tabs.Tab value="telemetry" data-testid="tab-telemetry">Telemetry</Tabs.Tab>
          <Tabs.Tab value="evidence" data-testid="tab-evidence" rightSection={(rec.evidence_counts.images + rec.evidence_counts.raman) > 0 ? <Badge size="xs" circle>{rec.evidence_counts.images + rec.evidence_counts.raman}</Badge> : null}>Evidence</Tabs.Tab>
          <Tabs.Tab value="thermal" data-testid="tab-thermal">Stage thermal</Tabs.Tab>
          <Tabs.Tab value="log" data-testid="tab-log">Log &amp; Notes</Tabs.Tab>
        </Tabs.List>
        <Tabs.Panel value="summary" pt="md"><SummaryTab rec={rec} /></Tabs.Panel>
        <Tabs.Panel value="review" pt="md"><RunReviewTab key={rec.key} recKey={rec.key} /></Tabs.Panel>
        <Tabs.Panel value="telemetry" pt="md"><TelemetryTab key={`${rec.key}-${version}`} recKey={rec.key} live={recording} /></Tabs.Panel>
        <Tabs.Panel value="evidence" pt="md"><EvidenceTab key={rec.key} recKey={rec.key} /></Tabs.Panel>
        <Tabs.Panel value="thermal" pt="md"><StageThermalTab key={rec.key} recKey={rec.key} /></Tabs.Panel>
        <Tabs.Panel value="log" pt="md"><LogNotesTab recKey={rec.key} rec={rec} version={version} onChanged={changed} /></Tabs.Panel>
      </Tabs>
    </Stack>
  );
}
