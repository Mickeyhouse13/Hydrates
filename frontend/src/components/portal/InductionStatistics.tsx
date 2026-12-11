/** Induction-time survival statistics by coating: a Kaplan-Meier curve of P(no hydrate yet) with censored runs marked, a table
 *  of medians, rates and the Weibull shape, the log-rank test between coatings held at the same subcooling, and how many more
 *  runs are needed. Computed by GET /api/onset/statistics from the same per-run results as the comparison above. */
import { useState } from 'react';
import { Alert, Button, Group, NumberInput, SegmentedControl, Select, Stack, Table, Text } from '@mantine/core';
import { get } from '../../utils/api';
import { fmtDuration } from './format';
import type { StatsGroup, StatsResult } from '../../types/onset';

// categorical slots 1-3 of the validated default palette (blue, orange, aqua), in a fixed order: bare glass, SBA-15, SBA-16
const SERIES = ['#257de0', '#f47230', '#00b894', '#6a4ce2', '#ec4647'];
const W = 900, H = 300, L = 56, R = 150, T = 12, B = 38, INK = '#666666';

const sci = (v: number | null | undefined) => (v == null ? '—' : v.toExponential(2));
const ci = (a: (number | null)[] | undefined, f: (v: number) => string) =>
  a && a[0] != null && a[1] != null ? `[${f(a[0])}, ${f(a[1])}]` : a && a[0] != null ? `[${f(a[0])}, —]` : '';
const label = (g: StatsGroup) => g.group + (g.subcooling_bin_k ? ` · ΔT ${g.subcooling_bin_k[0]}–${g.subcooling_bin_k[1]} K` : '');

/** Kaplan-Meier step curves: one line per group, a light band for the 95 % interval, + ticks for censored runs. */
export function KmPlot({ groups }: { groups: StatsGroup[] }) {
  const all = groups.flatMap((g) => [...g.km.steps.map((s) => s.t), ...g.km.censored_times]);
  if (all.length === 0) return null;
  const xmax = Math.max(...all) / 60 * 1.05 || 1;
  const sx = (s: number) => L + (s / 60 / xmax) * (W - L - R);
  const sy = (p: number) => T + (1 - p) * (H - T - B);
  const path = (g: StatsGroup, key: 's' | 'lo' | 'hi') => {
    let d = `M${sx(0)},${sy(1)}`;
    for (const st of g.km.steps) d += ` H${sx(st.t)} V${sy(st[key])}`;
    const end = Math.max(...g.km.censored_times, ...g.km.steps.map((s) => s.t), 0);
    return `${d} H${sx(end)}`;
  };
  const sAt = (g: StatsGroup, t: number) => g.km.steps.filter((s) => s.t <= t).reduce((_, s) => s.s, 1);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" data-testid="km-plot" aria-label="Kaplan-Meier: probability of no hydrate yet against time in the stability zone">
      {[0, 0.25, 0.5, 0.75, 1].map((p) => (
        <g key={p}><line x1={L} x2={W - R} y1={sy(p)} y2={sy(p)} stroke="#eeeeee" />
          <text x={L - 6} y={sy(p) + 4} textAnchor="end" fontSize={11} fill={INK}>{p.toFixed(2)}</text></g>
      ))}
      {[0, 0.5, 1].map((f) => (
        <text key={f} x={sx(f * xmax * 60)} y={H - B + 16} textAnchor={f === 0 ? 'start' : f === 1 ? 'end' : 'middle'} fontSize={11} fill={INK}>{(f * xmax).toFixed(0)}</text>
      ))}
      <text x={(L + W - R) / 2} y={H - 4} textAnchor="middle" fontSize={11} fill={INK}>minutes since entering the stability zone (T ≤ T_eq)</text>
      <text x={12} y={T + (H - T - B) / 2} transform={`rotate(-90 12 ${T + (H - T - B) / 2})`} textAnchor="middle" fontSize={11} fill={INK}>P(no hydrate yet)</text>
      {groups.map((g, i) => {
        const c = SERIES[i % SERIES.length];
        const last = g.km.steps.length ? g.km.steps[g.km.steps.length - 1].s : 1;
        const xEnd = sx(Math.max(...g.km.censored_times, ...g.km.steps.map((s) => s.t), 0));
        return (
          <g key={label(g)} data-testid="km-group">
            <path d={path(g, 'lo')} stroke={c} strokeOpacity={0.35} strokeWidth={1} strokeDasharray="3 3" fill="none" />
            <path d={path(g, 'hi')} stroke={c} strokeOpacity={0.35} strokeWidth={1} strokeDasharray="3 3" fill="none" />
            <path d={path(g, 's')} stroke={c} strokeWidth={2} fill="none" />
            {g.km.steps.map((st) => (
              <rect key={st.t} x={sx(st.t) - 6} y={sy(st.s) - 6} width={12} height={12} fill="transparent">
                <title>{`${label(g)}: P(no hydrate) ${st.s.toFixed(2)} after ${fmtDuration(st.t)} (95 % ${st.lo.toFixed(2)}–${st.hi.toFixed(2)}; ${st.n_risk} at risk, ${st.events} onset${st.events > 1 ? 's' : ''})`}</title>
              </rect>
            ))}
            {g.km.censored_times.map((t, k) => (
              <path key={`${t}-${k}`} d={`M${sx(t) - 4},${sy(sAt(g, t))} h8 M${sx(t)},${sy(sAt(g, t)) - 4} v8`} stroke={c} strokeWidth={2} data-testid="km-censor">
                <title>{`${label(g)}: no hydrate by ${fmtDuration(t)} (censored)`}</title>
              </path>
            ))}
            <text x={Math.min(xEnd, W - R) + 6} y={sy(last) + 4 + (i - (groups.length - 1) / 2) * 2} fontSize={11} fill="#191919">{label(g)}</text>
          </g>
        );
      })}
    </svg>
  );
}

export function InductionStatistics() {
  const [gas, setGas] = useState('CO2');
  const [groupBy, setGroupBy] = useState('coating');
  const [bin, setBin] = useState<number>(1);
  const [data, setData] = useState<StatsResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const load = () => {
    setBusy(true);
    get<StatsResult>('/api/onset/statistics', { gas, group_by: groupBy, subcooling_bin_k: bin })
      .then((d) => { setData(Array.isArray(d?.groups) ? d : null); setError(Array.isArray(d?.groups) ? null : 'unexpected reply'); })
      .catch((e: Error) => setError(e.message))
      .finally(() => setBusy(false));
  };
  const withData = (data?.groups ?? []).filter((g) => g.n > 0);
  return (
    <Stack gap="sm" data-testid="induction-stats">
      <Group align="flex-end" gap="sm">
        <Select label="Gas" size="xs" w={110} data={[{ value: 'CO2', label: 'CO₂' }, { value: 'CH4', label: 'CH₄' }]} value={gas} onChange={(v) => v && setGas(v)} allowDeselect={false} />
        <div>
          <Text size="xs" fw={500} mb={2}>Group by</Text>
          <SegmentedControl size="xs" value={groupBy} onChange={setGroupBy} data={[{ value: 'coating', label: 'Coating' }, { value: 'coating_cycle', label: 'Coating · first use / reused' }]} />
        </div>
        <NumberInput label="Subcooling bin (K, 0 = none)" size="xs" w={190} min={0} max={10} step={0.5} value={bin} onChange={(v) => setBin(Number(v) || 0)} />
        <Button size="xs" onClick={load} loading={busy} data-testid="stats-load">{data ? 'Recompute statistics' : 'Compute statistics'}</Button>
      </Group>
      {error && <Alert color="red" variant="light">The statistics could not be computed ({error}).</Alert>}
      {data && withData.length === 0 && <Text size="sm" c="dimmed" data-testid="stats-empty">No {gas === 'CO2' ? 'CO₂' : 'CH₄'} run has an induction time or a censoring time yet.</Text>}
      {data && withData.length > 0 && (
        <>
          <KmPlot groups={withData} />
          <Text size="xs" c="dimmed">Solid: Kaplan–Meier estimate (each onset at the middle of its bracket). Dashed: 95 % interval. +: a run that ended without hydrate (censored).</Text>
          <Table fz="xs" withTableBorder striped data-testid="stats-table">
            <Table.Thead><Table.Tr>
              <Table.Th>group</Table.Th><Table.Th>runs</Table.Th><Table.Th>onsets</Table.Th><Table.Th>censored</Table.Th>
              <Table.Th>KM median [95 %]</Table.Th><Table.Th>mean 1/λ [95 %]</Table.Th><Table.Th>J per volume (m⁻³ s⁻¹)</Table.Th>
              <Table.Th>J per wall area (m⁻² s⁻¹)</Table.Th><Table.Th>Weibull k [95 %]</Table.Th><Table.Th>runs for ±20 %</Table.Th>
            </Table.Tr></Table.Thead>
            <Table.Tbody>
              {withData.map((g) => (
                <Table.Tr key={label(g)}>
                  <Table.Td>{label(g)}</Table.Td><Table.Td>{g.n}</Table.Td><Table.Td>{g.events}</Table.Td><Table.Td>{g.censored}</Table.Td>
                  <Table.Td title={g.km.median_range_s[0] != null ? `onsets at bracket start: ${fmtDuration(g.km.median_range_s[0])}; at bracket end: ${fmtDuration(g.km.median_range_s[1])}` : undefined}>
                    {g.km.median_s != null ? `${fmtDuration(g.km.median_s)} ${ci(g.km.median_ci_s, fmtDuration)}` : 'not reached'}</Table.Td>
                  <Table.Td>{g.exponential.mean_s != null ? `${fmtDuration(g.exponential.mean_s)} ${ci(g.exponential.mean_ci, fmtDuration)}` : g.exponential.lambda_ci[1] != null ? `> ${fmtDuration(1 / g.exponential.lambda_ci[1])}` : '—'}</Table.Td>
                  <Table.Td>{g.j_v_m3_s != null ? sci(g.j_v_m3_s) : g.n_without_length ? 'no length' : '—'}</Table.Td>
                  <Table.Td>{g.j_a_m2_s != null ? sci(g.j_a_m2_s) : g.n_without_length ? 'no length' : '—'}</Table.Td>
                  <Table.Td>{g.weibull.k != null ? `${g.weibull.k.toFixed(2)} ${ci(g.weibull.k_ci, (v) => v.toFixed(2))}` : '—'}</Table.Td>
                  <Table.Td>{g.planning?.runs_needed_for_20pct ?? '—'}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
          {data.log_rank.map((t) => (
            <Text size="sm" key={t.subcooling_bin_k ? t.subcooling_bin_k[0] : 'all'} data-testid="stats-logrank">
              Log-rank{t.subcooling_bin_k ? ` (ΔT ${t.subcooling_bin_k[0]}–${t.subcooling_bin_k[1]} K)` : ''}: {t.chi2 != null ? `χ² = ${t.chi2.toFixed(2)}, ${t.df} df, p = ${t.p! < 0.001 ? '< 0.001' : t.p!.toFixed(3)}` : 'no onsets to compare'}
              {t.groups.length ? ` (${t.groups.map((g) => `${g.group}: ${g.observed} seen vs ${g.expected.toFixed(1)} expected`).join('; ')})` : ''}
              {t.pairwise.map((p) => ` · ${p.groups.join(' vs ')}: p = ${p.p != null ? p.p.toFixed(3) : '—'}`).join('')}
            </Text>
          ))}
          {data.log_rank.length === 0 && <Text size="sm" c="dimmed">No two groups share a subcooling bin, so no log-rank test (groups at different driving force are not compared).</Text>}
          {Object.entries(data.cnt_trend).map(([g, t]) => (
            <Text size="xs" key={g}>CNT trend, {g} (preliminary, {t.n_bins} bins, r² {t.r2.toFixed(2)}): slope {t.slope_k.toExponential(2)}{t.sigma_eff_j_m2 != null ? `, effective interfacial energy ≈ ${(t.sigma_eff_j_m2 * 1000).toFixed(1)} mJ/m²` : ''}.</Text>
          ))}
          {data.guards.length > 0 && (
            <Alert color="yellow" variant="light" p="xs" data-testid="stats-guards">
              {data.guards.map((m) => <Text size="xs" key={m}>{m}</Text>)}
            </Alert>
          )}
          {data.excluded.length > 0 && <Text size="xs" c="dimmed">Left out: {data.excluded.map((e) => `${e.run_id} (${e.reason})`).join('; ')}.</Text>}
          {data.notes.map((n) => <Text size="xs" c="dimmed" key={n}>{n}</Text>)}
        </>
      )}
    </Stack>
  );
}
