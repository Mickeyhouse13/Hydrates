/** Compare My Runs: uncoated (bare glass) against coated capillaries from this lab's reviewed runs. Counts of runs and distinct
 *  capillaries, reviewed onset outcomes, eligible front propagation rates, the conditions each group was held at, and every
 *  run left out with its reason. Everything comes from /api/kinetics/compare-my-runs, which reads the shared eligibility rule. */
import { useEffect, useState } from 'react';
import { Alert, Anchor, Badge, Checkbox, Group, Loader, NumberInput, Stack, Table, Text } from '@mantine/core';
import { Link } from 'react-router-dom';
import { get } from '../../utils/api';
import { fmtDuration } from '../portal/format';

interface OnsetGroup { group: string; n: number; events: number; censored: number; median_s: number | null; median_range_s: (number | null)[];
  subcooling_bin_k: [number, number] | null; pressure_bin_bar: [number, number] | null; n_capillaries: number }
interface ClassGroup {
  class: 'uncoated' | 'coated' | 'not recorded'; coatings: string[]; n_runs: number; n_capillaries: number;
  onset: { events: number; censored: number; groups: OnsetGroup[] };
  front_rate: { n: number; mean_um_s: number | null; sd_um_s: number | null; runs: { run_id: string; rate_um_s: number | null; sigma_um_s: number | null; capillary: string | null }[] };
  conditions: { hold_subcooling_k: [number, number] | null; pressure_bar: [number, number] | null };
}
export interface CompareMyRunsResult {
  gas: string; study: string | null; tolerances: { subcooling_k: number; pressure_bar: number }; include_simulated: boolean;
  eligibility_rule: string; cohort_rule: string; groups: ClassGroup[];
  excluded: { run_id: string; name: string | null; result: string; reason: string; codes: string[] }[];
  log_rank: { chi2: number | null; df: number; p: number | null; subcooling_bin_k: [number, number] | null; pressure_bin_bar: [number, number] | null }[];
  guards: string[]; km_note: string; note: string;
}

const rng = (r: [number, number] | null, u: string, d = 1) => (r ? (r[0] === r[1] ? `${r[0].toFixed(d)} ${u}` : `${r[0].toFixed(d)}–${r[1].toFixed(d)} ${u}`) : 'not measured');

export function CompareMyRuns() {
  const [tolK, setTolK] = useState(1);
  const [tolBar, setTolBar] = useState(2);
  const study = '';
  const [sims, setSims] = useState(false);
  const [data, setData] = useState<CompareMyRunsResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    get<CompareMyRunsResult>('/api/kinetics/compare-my-runs', { subcooling_tolerance_k: tolK, pressure_tolerance_bar: tolBar, study, include_simulated: String(sims) })
      .then((d) => { if (!alive) return; const ok = Array.isArray(d?.groups) && Array.isArray(d?.excluded); setData(ok ? d : null); setError(ok ? null : 'unexpected reply'); })
      .catch((e: Error) => { if (alive) setError(e.message); });
    return () => { alive = false; };
  }, [tolK, tolBar, study, sims]);
  return (
    <Stack gap="sm" data-testid="compare-my-runs">
      <Group align="flex-end" gap="sm">
        <NumberInput label="Subcooling tolerance (K)" size="xs" w={170} min={0} max={10} step={0.5} value={tolK} onChange={(v) => setTolK(Number(v) || 0)} data-testid="cmr-tol-k" />
        <NumberInput label="Pressure tolerance (bar)" size="xs" w={170} min={0} max={50} step={0.5} value={tolBar} onChange={(v) => setTolBar(Number(v) || 0)} />
        <Checkbox size="xs" label="Include simulated runs (labelled, for testing)" checked={sims} onChange={(e) => setSims(e.currentTarget.checked)} data-testid="cmr-simulated" />
      </Group>
      {error && <Alert color="red" variant="light">Compare My Runs could not be computed ({error}).</Alert>}
      {!data && !error && <Loader size="sm" />}
      {data && (
        <>
          <Text size="xs" c="dimmed">Cohort: {data.cohort_rule}. Eligibility rule {data.eligibility_rule}. {data.note}</Text>
          {data.groups.length === 0 ? (
            <Text size="sm" c="dimmed" data-testid="cmr-empty">No reviewed run is eligible yet. Record Run Review verdicts; the runs left out are listed below with their reasons.</Text>
          ) : (
            <Table fz="xs" withTableBorder striped data-testid="cmr-table">
              <Table.Thead><Table.Tr>
                <Table.Th>group</Table.Th><Table.Th>coatings</Table.Th><Table.Th>runs</Table.Th><Table.Th>capillaries</Table.Th>
                <Table.Th>onsets / censored</Table.Th><Table.Th>KM median per matched cell (approx.)</Table.Th><Table.Th>front rate (eligible fits)</Table.Th>
                <Table.Th>hold ΔT</Table.Th><Table.Th>pressure</Table.Th>
              </Table.Tr></Table.Thead>
              <Table.Tbody>
                {data.groups.map((g) => (
                  <Table.Tr key={g.class} data-testid={`cmr-group-${g.class.replace(' ', '-')}`}>
                    <Table.Td><Badge size="xs" color={g.class === 'coated' ? 'indigo' : g.class === 'uncoated' ? 'teal' : 'gray'}>{g.class}</Badge></Table.Td>
                    <Table.Td>{g.coatings.join(', ')}</Table.Td>
                    <Table.Td data-testid="cmr-runs">{g.n_runs}</Table.Td><Table.Td data-testid="cmr-capillaries">{g.n_capillaries}</Table.Td>
                    <Table.Td>{g.onset.events} / {g.onset.censored}</Table.Td>
                    <Table.Td>{g.onset.groups.map((o) => `${o.subcooling_bin_k ? `${o.subcooling_bin_k[0]}–${o.subcooling_bin_k[1]} K` : 'all ΔT'}: ${o.median_s != null ? fmtDuration(o.median_s) : 'not reached'} (n ${o.n})`).join(' · ') || '—'}</Table.Td>
                    <Table.Td>{g.front_rate.n ? `${g.front_rate.mean_um_s!.toFixed(2)}${g.front_rate.sd_um_s != null ? ` ± ${g.front_rate.sd_um_s.toFixed(2)} (SD)` : ''} µm/s, n ${g.front_rate.n}` : 'none eligible'}</Table.Td>
                    <Table.Td>{rng(g.conditions.hold_subcooling_k, 'K', 2)}</Table.Td><Table.Td>{rng(g.conditions.pressure_bar, 'bar')}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          )}
          {data.log_rank.filter((t) => t.chi2 != null).map((t, i) => (
            <Text size="xs" key={i}>Log-rank (exploratory){t.subcooling_bin_k ? `, ΔT ${t.subcooling_bin_k[0]}–${t.subcooling_bin_k[1]} K` : ''}: χ² = {t.chi2!.toFixed(2)}, {t.df} df, p = {t.p! < 0.001 ? '< 0.001' : t.p!.toFixed(3)}</Text>
          ))}
          <Text size="xs" c="dimmed">{data.km_note}</Text>
          {data.guards.length > 0 && (
            <Alert color="yellow" variant="light" p="xs" title="Limits of this comparison">{data.guards.map((m) => <Text size="xs" key={m}>{m}</Text>)}</Alert>
          )}
          {data.excluded.length > 0 && (
            <Stack gap={2} data-testid="cmr-excluded">
              <Text size="xs" fw={600}>Left out ({data.excluded.length})</Text>
              <Table fz="xs" withTableBorder>
                <Table.Tbody>
                  {data.excluded.map((e, i) => (
                    <Table.Tr key={`${e.run_id}-${e.result}-${i}`}>
                      <Table.Td w={140}><Anchor component={Link} to={`/experiments/${encodeURIComponent(e.run_id)}?tab=review`} size="xs">{e.name || e.run_id}</Anchor></Table.Td>
                      <Table.Td w={150}>{e.result}</Table.Td>
                      <Table.Td>{e.reason}{e.codes.length ? <Text span size="xs" c="dimmed" ff="monospace"> {e.codes.join(' ')}</Text> : null}</Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </Stack>
          )}
        </>
      )}
    </Stack>
  );
}
