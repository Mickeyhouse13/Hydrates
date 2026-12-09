/** Hydrate onset across runs, grouped by capillary coating (bare glass / SBA-15 / SBA-16 / …): the input to induction-time
 *  statistics. Censored runs (no onset by their last spectrum) are shown as lower bounds, never dropped. Loaded on request:
 *  it analyses every run's spectra. */
import { useState } from 'react';
import { Alert, Badge, Button, Card, Group, Stack, Table, Text, Title } from '@mantine/core';
import { Link } from 'react-router-dom';
import { get } from '../../utils/api';
import { fmtDuration, fmtTs } from './format';
import { fmt } from '../evidence/peakMetrics';
import type { Compare, CompareRow } from '../../types/onset';
import { InductionStatistics } from './InductionStatistics';

const ORDER = ['bare glass', 'SBA-15', 'SBA-16'];
const groupRank = (g: string) => (ORDER.includes(g) ? ORDER.indexOf(g) : g === 'coating not recorded' ? 99 : 50);
const W = 900, L = 150, R = 20, ROW = 28, T = 8, B = 30, INK = '#64748b', DOT = '#2563eb';

/** Induction time of each run by coating: filled = onset seen; hollow with an arrow = censored (no onset yet: a lower bound). */
function Strip({ runs, groups }: { runs: CompareRow[]; groups: string[] }) {
  const v = (r: CompareRow) => (r.found ? r.induction_s : r.observed_without_onset_s);
  const pts = runs.filter((r) => v(r) != null && groups.includes(r.coating));
  if (pts.length === 0) return <Text size="xs" c="dimmed" data-testid="onset-strip-none">No run has an induction time yet (each needs a temperature record that crosses T_eq).</Text>;
  const xmax = Math.max(...pts.map((r) => v(r) as number)) / 60 * 1.08 || 1;
  const H = T + groups.length * ROW + B;
  const sx = (min: number) => L + (min / xmax) * (W - L - R);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" data-testid="onset-strip" data-points={pts.length}
      aria-label="Induction time from entering the stability zone, by capillary coating">
      {[0, 0.5, 1].map((f) => (
        <g key={f}><line x1={sx(f * xmax)} x2={sx(f * xmax)} y1={T} y2={H - B} stroke="#e2e8f0" />
          <text x={sx(f * xmax)} y={H - B + 14} textAnchor={f === 0 ? 'start' : f === 1 ? 'end' : 'middle'} fontSize={11} fill={INK}>{(f * xmax).toFixed(0)}</text></g>
      ))}
      <text x={(L + W - R) / 2} y={H - 2} textAnchor="middle" fontSize={11} fill="#475569">induction time (minutes from T ≤ T_eq)</text>
      {groups.map((g, i) => (
        <text key={g} x={L - 10} y={T + i * ROW + ROW / 2 + 4} textAnchor="end" fontSize={12} fill="#334155">{g}</text>
      ))}
      {pts.map((r, k) => {
        const y = T + groups.indexOf(r.coating) * ROW + ROW / 2 + ((k % 3) - 1) * 5;     // small jitter so equal times stay visible
        const x = sx((v(r) as number) / 60);
        return (
          <g key={r.run_id} data-censored={r.found ? 'no' : 'yes'}>
            {!r.found && <path d={`M${x + 6},${y} l8,0 m-4,-4 l4,4 l-4,4`} stroke={DOT} strokeWidth={1.5} fill="none" />}
            <circle cx={x} cy={y} r={5} fill={r.found ? DOT : '#ffffff'} stroke={DOT} strokeWidth={2}>
              <title>{`${r.name}: ${r.found ? fmtDuration(r.induction_s) : `no onset after ${fmtDuration(r.observed_without_onset_s)} (censored)`}${r.subcooling_k != null ? ` · ΔT ${r.subcooling_k.toFixed(2)} K` : ''}`}</title>
            </circle>
          </g>
        );
      })}
    </svg>
  );
}

export function OnsetComparison() {
  const [asked, setAsked] = useState(false);
  const [data, setData] = useState<Compare | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const load = () => {
    setAsked(true); setBusy(true);
    get<Compare>('/api/onset/compare')
      .then((d) => { setData(Array.isArray(d?.runs) ? d : null); setError(Array.isArray(d?.runs) ? null : 'unexpected reply'); })
      .catch((e: Error) => setError(e.message))
      .finally(() => setBusy(false));
  };

  const groups = [...new Set((data?.runs ?? []).map((r) => r.coating))].sort((a, b) => groupRank(a) - groupRank(b) || a.localeCompare(b));
  const runs = [...(data?.runs ?? [])].sort((a, b) => groupRank(a.coating) - groupRank(b.coating) || (a.created_utc ?? '').localeCompare(b.created_utc ?? ''));
  return (
    <Card withBorder p="md" data-testid="onset-compare">
      <Group justify="space-between" mb="xs">
        <Title order={5}>Hydrate onset by capillary coating</Title>
        <Button size="compact-sm" variant={asked ? 'subtle' : 'light'} loading={busy} onClick={load} data-testid="onset-compare-load">{asked ? 'Recompute' : 'Compare runs'}</Button>
      </Group>
      {!asked && <Text size="sm" c="dimmed">Onset, induction time and subcooling at onset of every run with Raman spectra, grouped bare glass / SBA-15 / SBA-16.</Text>}
      {error && <Alert color="red" variant="light">The comparison could not be computed ({error}).</Alert>}
      {data && data.runs.length === 0 && <Text size="sm" c="dimmed" data-testid="onset-compare-empty">No run has Raman spectra yet.</Text>}
      {data && data.runs.length > 0 && (
        <Stack gap="sm">
          <Table fz="sm" withTableBorder data-testid="onset-compare-groups">
            <Table.Thead><Table.Tr><Table.Th>coating</Table.Th><Table.Th>runs</Table.Th><Table.Th>with onset</Table.Th><Table.Th>censored</Table.Th><Table.Th>median induction (onsets only)</Table.Th></Table.Tr></Table.Thead>
            <Table.Tbody>
              {[...data.by_coating].sort((a, b) => groupRank(a.coating) - groupRank(b.coating)).map((g) => (
                <Table.Tr key={g.coating}><Table.Td>{g.coating}</Table.Td><Table.Td>{g.runs}</Table.Td><Table.Td>{g.with_onset}</Table.Td>
                  <Table.Td>{g.censored}</Table.Td><Table.Td>{g.median_induction_s != null ? fmtDuration(g.median_induction_s) : '—'}</Table.Td></Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
          <Text size="xs" c="dimmed">{data.note}</Text>
          <Strip runs={data.runs} groups={groups} />
          <Text size="xs" c="dimmed">Filled: onset seen. Hollow with an arrow: no onset by the run's last spectrum (censored), so the true time is longer.</Text>
          <details>
            <summary><Text span size="xs">Every run ({data.runs.length})</Text></summary>
            <Table fz="xs" striped mt={4} data-testid="onset-compare-runs">
              <Table.Thead><Table.Tr>
                <Table.Th>run</Table.Th><Table.Th>coating</Table.Th><Table.Th>capillary (use)</Table.Th><Table.Th>gas / bar</Table.Th><Table.Th>T_eq °C</Table.Th>
                <Table.Th>onset</Table.Th><Table.Th>induction</Table.Th><Table.Th>ΔT bulk K</Table.Th><Table.Th>ΔT pores K</Table.Th><Table.Th>source</Table.Th>
              </Table.Tr></Table.Thead>
              <Table.Tbody>
                {runs.map((r) => (
                  <Table.Tr key={r.run_id}>
                    <Table.Td><Link to={`/raman-microscope?run=${encodeURIComponent(r.run_id)}`}>{r.name}</Link></Table.Td>
                    <Table.Td>{r.coating}</Table.Td><Table.Td>{r.capillary ?? '—'}{r.cycle ? ` (${r.cycle})` : ''}</Table.Td>
                    <Table.Td title={r.pressure_source}>{r.gas ?? '—'} / {fmt(r.pressure_bar, 1)}</Table.Td><Table.Td>{fmt(r.t_eq_c, 2)}</Table.Td>
                    <Table.Td>{r.found ? fmtTs(r.onset_utc) : <Badge size="xs" color="gray" variant="light">censored</Badge>}</Table.Td>
                    <Table.Td>{r.found ? fmtDuration(r.induction_s) : r.observed_without_onset_s != null ? `> ${fmtDuration(r.observed_without_onset_s)}` : '—'}</Table.Td>
                    <Table.Td>{fmt(r.subcooling_k, 2)}</Table.Td><Table.Td>{fmt(r.subcooling_vs_pore_k, 2)}</Table.Td>
                    <Table.Td>{r.source}{r.confidence ? ` · ${r.confidence}` : ''}{r.flags.length ? ' ⚠' : ''}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </details>
          <Title order={6} mt="sm">Induction-time statistics</Title>
          <InductionStatistics />
        </Stack>
      )}
    </Card>
  );
}
