/** Coverage of a saved run, per channel: how many samples carry a valid reading, the first and last valid reading, and
 * every gap with its run time and UTC. A Lab Controller gap links to its moment on the monitor page that charts it. */
import { useEffect, useState } from 'react';
import { Anchor, Badge, Card, Group, ScrollArea, Stack, Table, Text, Title } from '@mantine/core';
import { Link } from 'react-router-dom';
import { portalApi } from '../../utils/portalApi';
import type { ChannelCoverage, CoverageGap, RunCoverage } from '../../types/portal';
import { labLink } from '../lab/data';
import { fmtTs } from './format';

/** The Lab Controller page that charts a channel, or null when no monitor page shows it. */
function pageFor(channel: string): { path: string; label: string } | null {
  if (channel.startsWith('te_')) return { path: '/thermal', label: 'Thermal & Pressure' };
  if (channel.startsWith('pump_rate') || channel.startsWith('bronkhorst_water')) return { path: '/hydrodynamics', label: 'Hydrodynamics' };
  return null;
}

const runTime = (s: number) => {
  const t = Math.max(0, Math.round(s));
  return t < 3600 ? `+${Math.floor(t / 60)}:${String(t % 60).padStart(2, '0')}` : `+${(t / 3600).toFixed(2)} h`;
};
const value = (v: number) => String(+v.toFixed(4)).replace('-', '−');

function GapLine({ g, link }: { g: CoverageGap; link: string | null }) {
  const text = `${runTime(g.from_s)} → ${runTime(g.to_s)} (${g.duration_s.toFixed(1)} s) · ${g.reason}`;
  return (
    <Group gap="xs" wrap="nowrap" data-testid="coverage-gap">
      {link ? <Anchor component={Link} to={link} size="xs" data-testid="coverage-gap-link" title={g.from_utc ?? undefined}>{text}</Anchor>
        : <Text size="xs" title={g.from_utc ?? undefined}>{text}</Text>}
    </Group>
  );
}

function Row({ c, cov, recKey }: { c: ChannelCoverage; cov: RunCoverage; recKey: string }) {
  const page = cov.source_mode === 'LAB_CONTROLLER' ? pageFor(c.channel) : null;
  const start = cov.started_unix ?? null;
  const link = (g: CoverageGap) => (page && start !== null ? labLink(page.path, { run: recKey, at: start + g.from_s }) : null);
  const color = c.n_valid === 0 ? 'red' : c.gaps.length ? 'orange' : 'green';
  return (
    <Table.Tr data-testid={`coverage-${c.channel}`} data-gaps={c.gaps.length}>
      <Table.Td><Text size="xs" ff="monospace">{c.channel}</Text></Table.Td>
      <Table.Td><Text size="xs">{c.unit}</Text></Table.Td>
      <Table.Td><Badge size="xs" variant="light" color={color}>{c.n_valid}/{c.n_samples} · {c.coverage_pct}%</Badge>
        {(c.n_stale > 0 || c.n_missing > 0) && <Text size="xs" c="dimmed">{[c.n_stale ? `${c.n_stale} stale` : '', c.n_missing ? `${c.n_missing} missing` : ''].filter(Boolean).join(', ')}</Text>}</Table.Td>
      <Table.Td><Text size="xs">{c.first_valid ? `${runTime(c.first_valid.t_run_s)}${c.first_valid.collected_utc ? ` · read ${fmtTs(c.first_valid.collected_utc)}` : ''}` : '—'}</Text></Table.Td>
      <Table.Td><Text size="xs" data-testid={`coverage-${c.channel}-last`}>{c.last_valid ? `${value(c.last_valid.value)} ${c.unit} at ${runTime(c.last_valid.t_run_s)}${c.last_valid.collected_utc ? ` · read ${fmtTs(c.last_valid.collected_utc)}` : ''}` : '—'}</Text></Table.Td>
      <Table.Td>
        {c.gaps.length === 0 ? <Text size="xs" c="dimmed">none</Text> : (
          <Stack gap={2}>
            {c.gaps.slice(0, 5).map((g) => <GapLine key={`${g.from_s}-${g.to_s}`} g={g} link={link(g)} />)}
            {c.gaps.length > 5 && <Text size="xs" c="dimmed">and {c.gaps.length - 5} more (all in run/coverage.json of the package)</Text>}
          </Stack>
        )}
      </Table.Td>
    </Table.Tr>
  );
}

export function CoverageCard({ recKey, refreshKey = 0 }: { recKey: string; refreshKey?: number }) {
  const [cov, setCov] = useState<RunCoverage | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    void portalApi.coverage(recKey).then((r) => { if (!alive) return; if (r.ok) { setCov(r.data); setErr(null); } else setErr(r.error.error); });
    return () => { alive = false; };
  }, [recKey, refreshKey]);
  if (err) return <Text size="xs" c="red" data-testid="coverage-error">Coverage unavailable: {err}</Text>;
  if (!cov) return null;
  if (!cov.available) return <Text size="xs" c="dimmed" data-testid="coverage-unavailable">Coverage unavailable: {cov.reason}</Text>;
  const withGaps = cov.channels.filter((c) => c.gaps.length).length;
  return (
    <Card withBorder p="sm" data-testid="coverage-card">
      <Group justify="space-between" mb={4}>
        <Title order={5}>Channel coverage</Title>
        <Text size="xs" c="dimmed" data-testid="coverage-summary">
          {cov.n_samples} samples over {(cov.duration_s ?? 0).toFixed(1)} s{cov.median_interval_s ? ` · every ${cov.median_interval_s.toFixed(2)} s` : ''}
          {' · '}{withGaps ? `${withGaps} of ${cov.channels.length} channels have gaps` : 'no gaps'}
          {cov.frame_gaps.length ? ` · ${cov.frame_gaps.length} span${cov.frame_gaps.length > 1 ? 's' : ''} with no sample at all` : ''}
        </Text>
      </Group>
      <Text size="xs" c="dimmed" mb={4}>A gap is a span with no valid reading longer than {cov.gap_threshold_s?.toFixed(1)} s, or with stale or missing readings. Times are run time; hover for UTC.
        {cov.source_mode === 'LAB_CONTROLLER' ? ' Gap links open the saved run on its monitor page with the moment marked.' : ''}</Text>
      <ScrollArea>
        <Table fz="xs" striped data-testid="coverage-table">
          <Table.Thead><Table.Tr><Table.Th>Channel</Table.Th><Table.Th>Unit</Table.Th><Table.Th>Valid</Table.Th><Table.Th>First valid</Table.Th><Table.Th>Last valid</Table.Th><Table.Th>Gaps</Table.Th></Table.Tr></Table.Thead>
          <Table.Tbody>{cov.channels.map((c) => <Row key={c.channel} c={c} cov={cov} recKey={recKey} />)}</Table.Tbody>
        </Table>
      </ScrollArea>
    </Card>
  );
}
