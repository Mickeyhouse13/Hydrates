/** Which results this run supports (detectable onset, front propagation rate, measured subcooling, and what derives from them),
 *  with the reason codes, plain explanation and evidence for each it does not. The same backend rule is used by Run Review, the
 *  analysis tabs, cohorts and exports. Nothing is dropped silently. Read-only. */
import { useEffect, useState } from 'react';
import { Alert, Anchor, Badge, Card, Group, Stack, Table, Text, Title, Tooltip } from '@mantine/core';
import { portalApi } from '../../utils/portalApi';
import type { Eligibility, EligibilityItem, EligibilityStatus, EvidenceRef } from '../../types/eligibility';
import { fmtTs } from './format';

export function EligibilityCard({ recKey, refresh = 0, onEvidence }: { recKey: string; refresh?: number; onEvidence?: (r: EvidenceRef) => void }) {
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
        {e && <Badge variant="light" color={e.needs_review.length ? 'orange' : e.not_eligible.length ? 'yellow' : 'green'} data-testid="eligibility-count">
          supports {e.eligible.length} of {e.analyses.length}{e.needs_review.length ? ` · ${e.needs_review.length} need review` : ''}</Badge>}
      </Group>
      {cur?.error && <Alert color="red" variant="light">Eligibility could not be computed ({cur.error}).</Alert>}
      {e && <EligibilityTable e={e} onEvidence={onEvidence} />}
    </Card>
  );
}

const STATUS: Record<EligibilityStatus, { color: string; mark: string; text: string }> = {
  eligible: { color: 'green', mark: '✓', text: 'eligible' },
  not_eligible: { color: 'red', mark: '✕', text: 'not eligible' },
  needs_review: { color: 'orange', mark: '?', text: 'needs review' },
};

function refText(r: EvidenceRef): string {
  if (r.kind === 'moment') return `${r.label ?? 'moment'} ${r.utc ? fmtTs(r.utc) : ''}`;
  return `${r.kind} ${r.id}`;
}

function Details({ a }: { a: EligibilityItem }) {
  const out: string[] = [];
  if (a.analysis === 'detectable_onset' && a.verdict && a.eligible) {
    const v = a.verdict;
    out.push(a.result === 'event'
      ? `Onset (${v.detection_label ?? v.detection ?? 'detection not recorded'}, ${v.confidence ?? '?'} confidence) between ${v.bracket?.from_utc ? fmtTs(v.bracket.from_utc) : 'an unknown lower bound'} and ${v.bracket?.to_utc ? fmtTs(v.bracket.to_utc) : '—'}`
      : `Right-censored at ${v.censored_at?.utc ? fmtTs(v.censored_at.utc) : '—'} (no onset through the last usable observation)`);
    out.push(`Reviewed by ${v.actor ?? 'reviewer'}, ${fmtTs(v.utc)}${v.revision ? ` · revision ${v.revision}` : ''}`);
  }
  if (a.induction_time && !a.induction_time.available && a.eligible) out.push(`Induction time unavailable: ${a.induction_time.reason}`);
  if (a.rate) out.push(`${a.rate.v_um_s.toFixed(2)} ± ${a.rate.ci95_halfwidth_um_s.toFixed(2)} µm/s (95%) over ${a.fit_interval?.t_from_s ?? '—'}–${a.fit_interval?.t_to_s ?? '—'} s, ${a.n_points} points; ${a.rate.uncertainty_basis}`);
  if (a.analysis === 'measured_subcooling') {
    if (a.temperature) out.push(`Temperature: ${a.temperature.label}, measured at the ${a.temperature.location}`);
    if (a.equilibrium_model) out.push(`Equilibrium model ${a.equilibrium_model.id} (${a.equilibrium_model.version})`);
    const c = a.coverage, gauge = a.pressure?.basis === 'gauge';
    if (gauge) out.push(`Pressure: ${a.pressure!.bar_abs?.toFixed(2)} bar, ${a.pressure!.source}`);
    if (a.pressure?.uncertainty) out.push(`Pressure uncertainty ±${a.pressure.uncertainty.pressure_bar.toFixed(2)} bar, which is ±${a.pressure.uncertainty.subcooling_k.toFixed(2)} K of subcooling (${a.pressure.uncertainty.basis})`);
    if (c?.pressure?.assessed) out.push(`Pressure coverage: ${c.pressure.ok ? gauge ? 'readings often enough' : 'continuous' : 'gaps'} (longest ${c.pressure.max_gap_s} s, limit ${c.pressure.gap_limit_s} s)`);
    if (c?.temperature?.assessed) out.push(`Temperature coverage: ${c.temperature.ok ? 'continuous' : 'gaps'} (longest ${c.temperature.max_gap_s} s)`);
  }
  if (a.analysis === 'planning_estimate') (a.inputs ?? []).forEach((i) => out.push(`${i.name}: ${i.provenance ?? 'unknown'}`));
  return <>{out.map((t) => <Text key={t} size="xs" c="dimmed">{t}</Text>)}</>;
}

/** The eligibility list itself, for a run in this app or one reopened from a package. */
export function EligibilityTable({ e, onEvidence }: { e: Eligibility; onEvidence?: (r: EvidenceRef) => void }) {
  return (
    <Stack gap={4}>
      <Table fz="xs" verticalSpacing={3}>
        <Table.Tbody>
          {e.analyses.map((a) => {
            const st = STATUS[a.status] ?? STATUS.not_eligible;
            return (
              <Table.Tr key={a.analysis} data-testid="eligibility-row" data-analysis={a.analysis} data-eligible={a.eligible ? 'yes' : 'no'} data-status={a.status}>
                <Table.Td w={24}><Badge size="xs" circle color={st.color} aria-label={st.text}>{st.mark}</Badge></Table.Td>
                <Table.Td>
                  <Group gap={6}><Text size="xs" fw={600}>{a.label}</Text>{a.status !== 'eligible' && <Text size="xs" c={st.color === 'red' ? 'red.8' : 'orange.8'}>{st.text}</Text>}</Group>
                  {a.reasons.map((r) => (
                    <Text key={r.code + r.text} size="xs" c="red.8" data-testid="eligibility-reason">
                      <Tooltip label={`reason code ${r.code}`}><Text span ff="monospace" size="xs" c="dimmed">{r.code}</Text></Tooltip> {r.text}
                      {r.evidence.slice(0, 4).map((ref, i) => (
                        <span key={i}> · {onEvidence ? <Anchor size="xs" component="button" onClick={() => onEvidence(ref)} data-testid="eligibility-evidence">{refText(ref)}</Anchor> : refText(ref)}</span>
                      ))}
                    </Text>
                  ))}
                  <Details a={a} />
                </Table.Td>
              </Table.Tr>
            );
          })}
        </Table.Tbody>
      </Table>
      <Text size="xs" c="dimmed" data-testid="eligibility-context">
        Time zero: {e.time_zero.available ? `${e.time_zero.rule.replace(/_/g, ' ')} at ${fmtTs(e.time_zero.utc)}` : `unavailable (${e.time_zero.reason})`} · {e.time_zero.defined_by}.
        {' '}Analysis window {e.window.basis}. Study cohort: {e.cohort.included ? 'included' : `not included (${e.cohort.reasons.map((r) => r.text).join('; ')})`}.
        {e.source.simulated && ' Simulated run: labelled, available for testing.'}
      </Text>
      <Text size="xs" c="dimmed">
        Evidence: {e.evidence.usable_spectra} of {e.evidence.spectra} spectra and {e.evidence.usable_frames} of {e.evidence.frames} frames usable
        {e.evidence.unreadable_spectra.length ? ` · ${e.evidence.unreadable_spectra.length} unreadable` : ''}
        {e.evidence.spectra_without_time.length + e.evidence.frames_without_time.length ? ` · ${e.evidence.spectra_without_time.length + e.evidence.frames_without_time.length} without acquisition time` : ''}.
        ISCO pump pressure is never used as reactor pressure. Rule {e.rule_version}.
      </Text>
    </Stack>
  );
}
