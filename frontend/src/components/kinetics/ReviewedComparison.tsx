/** Reviewed induction-time comparison (Formation Kinetics). Only Run Review verdicts enter: onset confirmed is an event between
 *  the reviewer's bracket, no onset is censored at the reviewer's last usable observation, and every other run is listed with
 *  the reason it is left out. Groups are split by hold subcooling and pressure, so groups compared share their driving force. */
import { useEffect, useState } from 'react';
import { Alert, Anchor, Badge, Checkbox, Group, Loader, NativeSelect, NumberInput, Stack, Table, Text, UnstyledButton } from '@mantine/core';
import { Link } from 'react-router-dom';
import { get } from '../../utils/api';
import { fmtDuration } from '../portal/format';
import { KmPlot } from '../portal/InductionStatistics';
import type { ReviewedComparisonResult, ReviewedGroup } from '../../types/onset';

const FACTORS = [{ value: 'gas', label: 'Gas' }, { value: 'coating', label: 'Coating' }, { value: 'capillary', label: 'Capillary' }, { value: 'cycle', label: 'Cycle' }];
const range = (r: [number, number] | null | undefined, unit: string, d = 1) => (r ? (r[0] === r[1] ? `${r[0].toFixed(d)} ${unit}` : `${r[0].toFixed(d)}–${r[1].toFixed(d)} ${unit}`) : '—');
const ci = (a: (number | null)[] | undefined) => (a && a[0] != null ? ` [${fmtDuration(a[0])}, ${a[1] != null ? fmtDuration(a[1]) : '—'}]` : '');
const groupLabel = (g: ReviewedGroup) => g.group
  + (g.subcooling_bin_k ? ` · ΔT ${g.subcooling_bin_k[0]}–${g.subcooling_bin_k[1]} K` : '')
  + (g.pressure_bin_bar ? ` · ${g.pressure_bin_bar[0]}–${g.pressure_bin_bar[1]} bar` : '');

export function ReviewedComparison() {
  const [gas, setGas] = useState('CO2');
  const [factors, setFactors] = useState<string[]>(['coating']);
  const [bin, setBin] = useState<number>(1);
  const [pbin, setPbin] = useState<number>(2);
  const [study, setStudy] = useState('');
  const [sims, setSims] = useState(false);
  const [studies, setStudies] = useState<{ id: string; title: string }[]>([]);
  const [data, setData] = useState<ReviewedComparisonResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  useEffect(() => {
    get<{ studies?: { id: string; title: string }[] }>('/api/studies').then((d) => setStudies(Array.isArray(d?.studies) ? d.studies : [])).catch(() => setStudies([]));
  }, []);
  const groupBy = FACTORS.map((f) => f.value).filter((f) => factors.includes(f)).join(',');
  useEffect(() => {
    if (!groupBy) return;
    let alive = true;
    get<ReviewedComparisonResult>('/api/kinetics/reviewed-comparison', { gas, group_by: groupBy, subcooling_bin_k: bin, pressure_bin_bar: pbin, study, include_simulated: String(sims) })
      .then((d) => { if (!alive) return; const ok = Array.isArray(d?.groups) && Array.isArray(d?.excluded); setData(ok ? d : null); setError(ok ? null : 'unexpected reply'); })
      .catch((e: Error) => { if (alive) setError(e.message); });
    return () => { alive = false; };
  }, [gas, groupBy, bin, pbin, study, sims]);
  const withData = (data?.groups ?? []).filter((g) => g.n > 0);
  const used = withData.reduce((s, g) => s + g.n, 0);
  return (
    <Stack gap="sm" data-testid="reviewed-comparison">
      <Group align="flex-end" gap="sm">
        <NativeSelect label="Gas" size="xs" w={100} data={[{ value: 'CO2', label: 'CO₂' }, { value: 'CH4', label: 'CH₄' }]} value={gas}
          onChange={(e) => setGas(e.currentTarget.value)} data-testid="rc-gas" />
        <Checkbox.Group label="Group by" size="xs" value={factors} onChange={setFactors}>
          <Group gap="xs" mt={4}>{FACTORS.map((f) => <Checkbox key={f.value} value={f.value} label={f.label} data-testid={`rc-factor-${f.value}`} />)}</Group>
        </Checkbox.Group>
        <NumberInput label="Subcooling bin (K, 0 = none)" size="xs" w={170} min={0} max={10} step={0.5} value={bin} onChange={(v) => setBin(Number(v) || 0)} />
        <NumberInput label="Pressure bin (bar, 0 = none)" size="xs" w={170} min={0} max={50} step={0.5} value={pbin} onChange={(v) => setPbin(Number(v) || 0)} />
        <NativeSelect label="Study" size="xs" w={200} value={study} onChange={(e) => setStudy(e.currentTarget.value)} data-testid="rc-study"
          data={[{ value: '', label: 'All runs' }, { value: 'none', label: 'No study (exploratory)' }, ...studies.map((s) => ({ value: s.id, label: s.id }))]} />
        <Checkbox size="xs" label="Include simulated runs (labelled, for testing)" checked={sims} onChange={(e) => setSims(e.currentTarget.checked)} data-testid="rc-simulated" />
      </Group>
      {!groupBy && <Text size="sm" c="orange">Choose at least one factor to group by.</Text>}
      {error && <Alert color="red" variant="light" data-testid="rc-error">The reviewed comparison could not be computed ({error}).</Alert>}
      {!data && !error && groupBy && <Loader size="sm" />}
      {data && (
        <>
          <Text size="sm" data-testid="rc-summary">
            {used} reviewed run{used === 1 ? '' : 's'}{data.n_capillaries != null ? ` on ${data.n_capillaries} capillar${data.n_capillaries === 1 ? 'y' : 'ies'}` : ''} entered {withData.length} group{withData.length === 1 ? '' : 's'}; {data.excluded.length} left out (listed below).
            {' '}Source: {data.source}, outcome “{data.outcome}”. Cohort: {data.cohort_rule ?? 'reviewed runs'}; eligibility rule {data.eligibility_rule ?? '—'}.
          </Text>
          {data.matching && (
            <Text size="xs" c="dimmed" data-testid="rc-matching">
              Matched by declared criteria ({data.matching.declared.join('; ')}) and measured conditions ({data.matching.measured.join('; ')}).
              {' '}<Anchor size="xs" href={`/api/kinetics/reviewed-comparison.csv?${new URLSearchParams({ gas, group_by: groupBy, subcooling_bin_k: String(bin), pressure_bin_bar: String(pbin), study, include_simulated: String(sims) })}`}
                data-testid="rc-csv">Export CSV (onset intervals kept as from/to)</Anchor>
            </Text>
          )}
          {withData.length === 0 ? (
            <Text size="sm" c="dimmed" data-testid="rc-empty">No run has a reviewed onset or a reviewed no-onset for this gas yet. Record verdicts on each run's Run Review tab.</Text>
          ) : (
            <>
              <KmPlot groups={withData} />
              <Text size="xs" c="dimmed" data-testid="rc-km-note"><b>Approximation:</b> {data.km_note ?? 'the Kaplan–Meier curve places each reviewed onset at the middle of its interval.'} Solid: Kaplan–Meier estimate. Dashed: 95 % interval. +: reviewed no onset (censored at the last usable observation).</Text>
              <Table fz="xs" withTableBorder striped data-testid="rc-table">
                <Table.Thead><Table.Tr>
                  <Table.Th>group</Table.Th><Table.Th>runs</Table.Th><Table.Th>capillaries</Table.Th><Table.Th>onsets</Table.Th><Table.Th>censored</Table.Th>
                  <Table.Th>pressure</Table.Th><Table.Th>hold ΔT</Table.Th><Table.Th>KM median [95 %]</Table.Th>
                  <Table.Th>median if onsets at bracket start / end</Table.Th><Table.Th>widest bracket</Table.Th><Table.Th>mean 1/λ [95 %]</Table.Th><Table.Th>Weibull k</Table.Th>
                </Table.Tr></Table.Thead>
                <Table.Tbody>
                  {withData.map((g) => {
                    const id = groupLabel(g);
                    return (
                      <Table.Tr key={id} data-testid="rc-group">
                        <Table.Td>
                          <UnstyledButton onClick={() => setOpen(open === id ? null : id)} data-testid="rc-group-toggle">
                            <Text size="xs" fw={600} c="blue">{open === id ? '▾' : '▸'} {id}</Text>
                          </UnstyledButton>
                        </Table.Td>
                        <Table.Td>{g.n}</Table.Td>
                        <Table.Td data-testid="rc-capillaries">{g.n_capillaries ?? '—'}{g.repeated_capillaries?.length ? ` (repeat: ${g.repeated_capillaries.join(', ')})` : ''}</Table.Td>
                        <Table.Td data-testid="rc-events">{g.events}</Table.Td><Table.Td data-testid="rc-censored">{g.censored}</Table.Td>
                        <Table.Td>{range(g.pressure_range_bar, 'bar')}</Table.Td>
                        <Table.Td>{range(g.thermal_history.hold_subcooling_k, 'K', 2)}{g.thermal_history.n_lower_bound ? ` (${g.thermal_history.n_lower_bound} lower bound)` : ''}</Table.Td>
                        <Table.Td>{g.km.median_s != null ? `${fmtDuration(g.km.median_s)}${ci(g.km.median_ci_s)}` : 'not reached'}</Table.Td>
                        <Table.Td>{g.km.median_range_s[0] != null || g.km.median_range_s[1] != null ? `${g.km.median_range_s[0] != null ? fmtDuration(g.km.median_range_s[0]) : '—'} / ${g.km.median_range_s[1] != null ? fmtDuration(g.km.median_range_s[1]) : '—'}` : '—'}</Table.Td>
                        <Table.Td>{g.bracket_width_s ? fmtDuration(g.bracket_width_s.max) : '—'}</Table.Td>
                        <Table.Td>{g.exponential.mean_s != null ? `${fmtDuration(g.exponential.mean_s)}${ci(g.exponential.mean_ci)}` : '—'}</Table.Td>
                        <Table.Td>{g.weibull.k != null ? g.weibull.k.toFixed(2) : '—'}</Table.Td>
                      </Table.Tr>
                    );
                  })}
                </Table.Tbody>
              </Table>
              {withData.filter((g) => open === groupLabel(g)).map((g) => <GroupRuns key={groupLabel(g)} g={g} />)}
              {data.log_rank.map((t, i) => (
                <Text size="sm" key={i} data-testid="rc-logrank">
                  Log-rank{t.subcooling_bin_k ? ` (ΔT ${t.subcooling_bin_k[0]}–${t.subcooling_bin_k[1]} K` : ' ('}{t.pressure_bin_bar ? `${t.subcooling_bin_k ? ', ' : ''}${t.pressure_bin_bar[0]}–${t.pressure_bin_bar[1]} bar` : ''}):{' '}
                  {t.chi2 != null ? `χ² = ${t.chi2.toFixed(2)}, ${t.df} df, p = ${t.p! < 0.001 ? '< 0.001' : t.p!.toFixed(3)}` : 'no onsets to compare'}
                  {t.pairwise.map((p) => ` · ${p.groups.join(' vs ')}: p = ${p.p != null ? p.p.toFixed(3) : '—'}`).join('')}
                </Text>
              ))}
              {data.log_rank.length === 0 && <Text size="sm" c="dimmed" data-testid="rc-no-logrank">No two groups share a subcooling and pressure bin, so none are compared (groups held at different driving force or pressure are not compared).</Text>}
            </>
          )}
          {data.guards.length > 0 && (
            <Alert color="yellow" variant="light" p="xs" data-testid="rc-guards" title="Uncertainty">
              {data.guards.map((m) => <Text size="xs" key={m}>{m}</Text>)}
            </Alert>
          )}
          {data.excluded.length > 0 && (
            <Stack gap={2} data-testid="rc-excluded">
              <Text size="xs" fw={600}>Left out ({data.excluded.length})</Text>
              <Table fz="xs" withTableBorder>
                <Table.Tbody>
                  {data.excluded.map((e) => (
                    <Table.Tr key={e.run_id}>
                      <Table.Td w={160}><Anchor component={Link} to={`/experiments/${encodeURIComponent(e.run_id)}?tab=review`} size="xs">{e.run_id}</Anchor></Table.Td>
                      <Table.Td>{e.reason}</Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </Stack>
          )}
          {data.notes.map((n) => <Text size="xs" c="dimmed" key={n}>{n}</Text>)}
        </>
      )}
    </Stack>
  );
}

function GroupRuns({ g }: { g: ReviewedGroup }) {
  return (
    <Stack gap={2} data-testid="rc-group-runs">
      <Text size="xs" fw={600}>Runs in {groupLabel(g)}</Text>
      <Table fz="xs" withTableBorder>
        <Table.Thead><Table.Tr>
          <Table.Th>run</Table.Th><Table.Th>verdict</Table.Th><Table.Th>induction or censor time</Table.Th><Table.Th>bracket</Table.Th>
          <Table.Th>hold ΔT</Table.Th><Table.Th>pressure</Table.Th><Table.Th>capillary · cycle</Table.Th><Table.Th>reviewer’s reason</Table.Th>
        </Table.Tr></Table.Thead>
        <Table.Tbody>
          {g.runs.map((r) => (
            <Table.Tr key={r.run_id}>
              <Table.Td><Anchor component={Link} to={`/experiments/${encodeURIComponent(r.run_id)}?tab=review`} size="xs">{r.run_id}</Anchor></Table.Td>
              <Table.Td><Badge size="xs" color={r.verdict === 'onset_confirmed' ? 'green' : 'blue'} variant="light">{r.verdict === 'onset_confirmed' ? 'onset' : 'no onset'}</Badge></Table.Td>
              <Table.Td>{r.verdict === 'onset_confirmed' ? (r.induction_s != null ? fmtDuration(r.induction_s) : '—') : (r.observed_without_onset_s != null ? `> ${fmtDuration(r.observed_without_onset_s)}` : '—')}{r.induction_note ? ' (lower bound)' : ''}</Table.Td>
              <Table.Td>{r.induction_bracket_s ? `${fmtDuration(r.induction_bracket_s[0])} – ${fmtDuration(r.induction_bracket_s[1])}` : '—'}</Table.Td>
              <Table.Td>{r.hold_subcooling_k != null ? `${r.hold_subcooling_k.toFixed(2)} K` : '—'}</Table.Td>
              <Table.Td title={r.pressure_source ?? undefined}>{r.pressure_bar != null ? `${r.pressure_bar.toFixed(1)} bar` : '—'}</Table.Td>
              <Table.Td>{r.capillary ?? '—'} · {r.cycle ?? 1}</Table.Td>
              <Table.Td>{r.reason} <Text span size="xs" c="dimmed">({r.reviewed_by ?? 'reviewer'}, {r.evidence_links.length} evidence link{r.evidence_links.length === 1 ? '' : 's'})</Text></Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Stack>
  );
}
