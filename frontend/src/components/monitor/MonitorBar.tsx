/** Shared header of the monitoring pages: the run context, the page links that carry the run, window and time basis,
 * and one explicit state message (loading / no source / unavailable / no eligible samples). */
import { Alert, Anchor, Group, Text } from '@mantine/core';
import { Link } from 'react-router-dom';
import { RunContextBadge } from '../RunContextBadge';
import type { MonitorData } from '../../hooks/useMonitorData';
import { monitorLink, type MonitorParams } from '../../utils/monitor';

const PAGES = [{ to: '/', label: 'Overview' }, { to: '/pt-trajectory', label: 'P-T Trajectory' }, { to: '/thermal', label: 'Thermal & Pressure' }];

export function MonitorBar({ data, params, onOnly, here }: { data: MonitorData; params: MonitorParams; onOnly: (v: boolean) => void; here: string }) {
  const carry = { run: data.run?.run_id ?? params.run, basis: data.basis, from: params.from, to: params.to, at: params.at, follow: params.follow, only: params.only, note: params.note };
  return (
    <>
      <RunContextBadge run={data.run} windowed={params.only} onWindowedChange={data.review ? undefined : onOnly} />
      {data.review && data.run && (
        <Text size="xs" c="dimmed" data-testid="monitor-review-note">
          Saved record of run {data.run.run_id}: its own samples (source revision {data.run.source.bound_revision}, {data.run.source.label})
          {data.run.source.mismatch ? `, shown even though revision ${data.run.source.active_revision ?? 'none'} is the active source now` : ''}.
          {data.reduced ? ' Long record: reduced for display with min/max kept per interval.' : ''}
        </Text>
      )}
      <Group gap="md" data-testid="monitor-nav" aria-label="Monitoring pages">
        {PAGES.map((pg) => pg.to === here
          ? <Text key={pg.to} size="xs" fw={700}>{pg.label}</Text>
          : <Anchor key={pg.to} component={Link} to={monitorLink(pg.to, carry)} size="xs" data-testid={`monitor-link-${pg.to === '/' ? 'overview' : pg.to.slice(1)}`}>{pg.label}</Anchor>)}
        {data.run && <Anchor component={Link} to={`/experiments/${data.run.run_id}`} size="xs">Experimental Portal record</Anchor>}
      </Group>
      {data.state !== 'ready' && (
        <Alert variant="light" data-testid="monitor-state" data-state={data.state}
          color={data.state === 'unavailable' ? 'red' : data.state === 'loading' ? 'gray' : 'yellow'}
          title={{ loading: 'Loading…', 'no-source': 'No source is active', unavailable: 'Data unavailable', 'no-eligible': 'No eligible samples' }[data.state]}>
          {data.reason ?? (data.state === 'loading' ? 'Reading the run and its samples.' : '')}
        </Alert>
      )}
    </>
  );
}
