/** Hydrate onset for the selected run, from its saved Raman spectra (backend/mh100_app/onset.py).
 *  Shows the result the run is reported with (the operator's review if there is one, else the automatic one), the
 *  numbers that matter for coated vs uncoated comparisons (induction time from entering the stability zone, subcooling at
 *  onset, the pore-confinement estimate), the O-H indicator of each location over time, and the review controls. */
import { useEffect, useMemo, useState } from 'react';
import { Alert, Badge, Button, Card, Group, Select, SimpleGrid, Stack, Table, Text, TextInput, Title } from '@mantine/core';
import { useSearchParams } from 'react-router-dom';
import { get, postChecked } from '../../utils/api';
import { useAuth } from '../../hooks/auth';
import { fmtDuration, fmtTs } from '../portal/format';
import { fmt } from './peakMetrics';
import type { OnsetResult, SettingChange, Track, ReviewAction } from '../../types/onset';

const SETTING_LABEL: Record<string, string> = {
  objective: 'objective', grating: 'grating', laser: 'laser', hole_um: 'hole (µm)', range_cm1: 'range (cm⁻¹)', dark_correction: 'dark correction',
  ics_correction: 'ICS correction', denoise: 'denoise', nd_filter: 'ND filter', acq_time_s: 'acq. time (s)', accumulations: 'accumulations',
  spike_filter: 'spike filter',
};
const changeText = (cs: SettingChange[]) => cs.map((c) => `${SETTING_LABEL[c.setting] ?? c.setting} ${c.from ?? '—'} → ${c.to ?? '—'}`).join(', ');

const W = 900, H = 230, L = 60, R = 16, T = 14, B = 34;
const SERIES = '#2563eb', BASE = '#94a3b8', BRACKET = 'rgba(245, 158, 11, 0.18)', ZONE = '#0f766e', GRID = '#e2e8f0', INK = '#64748b';

/** The O-H bonded ratio of one location against minutes from t0, with the change threshold, the onset bracket and the
 *  moment the run entered the stability zone. */
function OhPlot({ track, t0, zOn, zoneT, bracket }: { track: Track; t0: number; zOn: number; zoneT: number | null; bracket: [number | null, number] | null }) {
  const oh = track.indicators.oh_ratio;
  const pts = oh.series.filter((p) => p.t !== null && p.ratio !== null) as { t: number; ratio: number; z: number | null; baseline: boolean; evidence_id: string; peak: boolean | null }[];
  if (pts.length === 0) return null;
  // one threshold per run of spectra with the same settings (each has its own baseline); a single run spans the plot
  const segs = oh.segments?.length ? oh.segments : [{ index: 0, from_t: null, to_t: null, baseline_median: oh.baseline_median, noise_scale: oh.noise_scale, changed: [] as SettingChange[] }];
  const thrs = segs.flatMap((s) => (s.baseline_median != null && s.noise_scale != null
    ? [{ v: s.baseline_median + zOn * s.noise_scale, from: segs.length > 1 ? s.from_t : null, to: segs.length > 1 ? s.to_t : null, key: s.index }] : []));
  const changes = segs.filter((s) => s.changed.length > 0 && s.from_t !== null) as { from_t: number; changed: SettingChange[]; index: number }[];
  const xs = pts.map((p) => (p.t - t0) / 60).concat(zoneT !== null ? [(zoneT - t0) / 60] : []);
  const ys = pts.map((p) => p.ratio).concat(thrs.map((t) => t.v));
  let [x0, x1] = [Math.min(...xs), Math.max(...xs)], [y0, y1] = [Math.min(...ys), Math.max(...ys)];
  if (x1 === x0) { x0 -= 1; x1 += 1; }
  if (y1 === y0) { y0 -= 0.1; y1 += 0.1; }
  const pad = (y1 - y0) * 0.08; y0 -= pad; y1 += pad;
  const sx = (v: number) => L + ((v - x0) / (x1 - x0)) * (W - L - R);
  const sy = (v: number) => T + ((y1 - v) / (y1 - y0)) * (H - T - B);
  const m = (t: number) => (t - t0) / 60;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" data-testid="onset-plot" data-points={pts.length}
      aria-label={`O–H bonded ratio at ${track.label} against minutes${zoneT !== null ? ' since entering the stability zone' : ''}`}>
      {[0, 0.5, 1].map((f) => { const v = y1 - f * (y1 - y0); return (
        <g key={f}><line x1={L} x2={W - R} y1={sy(v)} y2={sy(v)} stroke={GRID} />
          <text x={L - 6} y={sy(v) + 4} textAnchor="end" fontSize={11} fill={INK}>{v.toFixed(2)}</text></g>); })}
      {[0, 0.5, 1].map((f) => { const v = x0 + f * (x1 - x0); return (
        <text key={f} x={sx(v)} y={H - 16} textAnchor={f === 0 ? 'start' : f === 1 ? 'end' : 'middle'} fontSize={11} fill={INK}>{v.toFixed(1)}</text>); })}
      <text x={(L + W - R) / 2} y={H - 2} textAnchor="middle" fontSize={11} fill="#475569">
        {zoneT !== null ? 'minutes since the run entered the stability zone (T ≤ T_eq)' : 'minutes since this location’s first spectrum'}
      </text>
      {bracket && (
        <rect data-testid="onset-bracket" x={sx(m(bracket[0] ?? bracket[1]))} width={Math.max(2, sx(m(bracket[1])) - sx(m(bracket[0] ?? bracket[1])))}
          y={T} height={H - T - B} fill={BRACKET}><title>Onset lies in this interval: after the last spectrum without the change, by the first with it</title></rect>
      )}
      {zoneT !== null && (
        <g data-testid="onset-zone-line">
          <line x1={sx(m(zoneT))} x2={sx(m(zoneT))} y1={T} y2={H - B} stroke={ZONE} strokeDasharray="4 3" strokeWidth={1.5} />
          <text x={sx(m(zoneT)) + 4} y={T + 10} fontSize={11} fill={ZONE}>T ≤ T_eq</text>
        </g>
      )}
      {thrs.map((t, i) => {
        const x1 = t.from === null ? L : sx(m(t.from)), x2 = t.to === null ? W - R : sx(m(t.to));
        return (
          <g key={t.key} data-testid="onset-threshold">
            <line x1={x1} x2={Math.max(x2, x1 + 8)} y1={sy(t.v)} y2={sy(t.v)} stroke={INK} strokeDasharray="6 4" />
            {i === thrs.length - 1 && <text x={W - R - 4} y={sy(t.v) - 4} textAnchor="end" fontSize={11} fill={INK}>change threshold (z = {zOn})</text>}
          </g>
        );
      })}
      {changes.map((c) => (
        <g key={c.index} data-testid="onset-settings-marker">
          <line x1={sx(m(c.from_t)) - 3} x2={sx(m(c.from_t)) - 3} y1={T} y2={H - B} stroke="#7c3aed" strokeWidth={1.5} />
          <text x={sx(m(c.from_t)) - 6} y={H - B - 4} textAnchor="end" fontSize={11} fill="#7c3aed">settings changed</text>
          <title>{changeText(c.changed)}: spectra before and after are not compared</title>
        </g>
      ))}
      <path d={pts.map((p, i) => `${i ? 'L' : 'M'}${sx(m(p.t)).toFixed(1)},${sy(p.ratio).toFixed(1)}`).join(' ')} fill="none" stroke={BASE} strokeWidth={1} />
      {pts.map((p) => {
        const isOnset = track.onset?.evidence_id === p.evidence_id;
        return (
          <circle key={p.evidence_id} cx={sx(m(p.t))} cy={sy(p.ratio)} r={isOnset ? 6 : 4} strokeWidth={2}
            fill={p.baseline ? '#ffffff' : SERIES} stroke={p.baseline ? BASE : SERIES} data-baseline={p.baseline ? 'yes' : 'no'}>
            <title>{`${fmtTs(new Date(p.t * 1000).toISOString())} · ratio ${p.ratio.toFixed(3)}${p.z !== null ? ` · z ${p.z.toFixed(1)}` : ''}${p.baseline ? ' · baseline' : ''}${p.peak ? ' · band at ~3150 cm⁻¹' : ''}`}</title>
          </circle>
        );
      })}
    </svg>
  );
}

function Stat({ label, value, sub, testId }: { label: string; value: string; sub?: string; testId: string }) {
  return (
    <Stack gap={0} data-testid={testId}>
      <Text size="xs" c="dimmed">{label}</Text>
      <Text fw={600} size="lg">{value}</Text>
      {sub && <Text size="xs" c="dimmed">{sub}</Text>}
    </Stack>
  );
}

const bracketText = (b: [number | null, number | null] | undefined) =>
  b && b[0] !== null && b[1] !== null && b[0] !== b[1] ? `between ${fmtDuration(b[0])} and ${fmtDuration(b[1])}` : undefined;

/** refreshKey: bump to re-read. onOnset: the spectrum the run's onset is placed at (for the depth-scan marker). */
export function OnsetCard({ refreshKey = 0, onOnset }: { refreshKey?: number; onOnset?: (evidenceId: string | null) => void }) {
  const [sp] = useSearchParams();
  const runKey = sp.get('run');
  const { canWrite } = useAuth();
  const [loaded, setLoaded] = useState<{ key: string; data: OnsetResult | null; error: string | null } | null>(null);
  const [trackKey, setTrackKey] = useState<string | null>(null);
  const [setId, setSetId] = useState<string | null>(null);
  const [lastUsable, setLastUsable] = useState<string | null>(null);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [reviewErr, setReviewErr] = useState<string | null>(null);

  useEffect(() => {
    if (!runKey) return;
    let alive = true;
    get<OnsetResult>(`/api/onset/runs/${encodeURIComponent(runKey)}`)
      .then((d) => { if (alive) setLoaded(d && Array.isArray(d.tracks) && d.final ? { key: runKey, data: d, error: null } : { key: runKey, data: null, error: 'unexpected reply from the app server' }); })
      .catch((e: Error) => { if (alive) setLoaded({ key: runKey, data: null, error: e.message }); });
    return () => { alive = false; };
  }, [runKey, refreshKey]);
  const current = runKey && loaded?.key === runKey ? loaded : null;
  const data = current?.data ?? null;
  const onsetId = data?.final.found ? data.final.evidence_id ?? null : null;
  useEffect(() => { onOnset?.(onsetId); }, [onsetId, onOnset]);

  const ohTracks = useMemo(() => (data?.tracks ?? []).filter((t) => t.indicators.oh_ratio.series.length > 0), [data]);
  const track = ohTracks.find((t) => t.key === trackKey) ?? ohTracks.find((t) => t.onset?.indicator === 'oh_ratio') ?? ohTracks[0] ?? null;

  if (!runKey) return null;
  const review = async (action: ReviewAction) => {
    setBusy(true); setReviewErr(null);
    try {
      const d = await postChecked<OnsetResult>(`/api/onset/runs/${encodeURIComponent(runKey)}/review`,
        { action, note: note.trim() || undefined, ...(action === 'set' ? { evidence_id: setId } : {}),
          ...((action === 'reject' || action === 'no_onset') && lastUsable ? { last_usable_evidence_id: lastUsable } : {}) });
      setLoaded({ key: runKey, data: d, error: null }); setNote(''); setSetId(null); setLastUsable(null);
    } catch (e) { setReviewErr((e as Error).message); }
    setBusy(false);
  };

  const f = data?.final, c = data?.conditions, cap = data?.capillary;
  const status = !f ? null : f.found
    ? { color: f.source === 'operator' ? 'green' : f.confidence === 'corroborated' ? 'blue' : 'yellow',
        text: f.source === 'operator' ? `Onset ${f.confidence === 'confirmed' ? 'confirmed' : 'set'} by ${f.by || 'operator'}` : `Onset · ${f.confidence}` }
    : f.outcome === 'inconclusive' ? { color: 'yellow', text: `Inconclusive (${f.by || 'operator'})` }
    : { color: 'gray', text: f.source === 'operator' ? `No onset through the last usable observation (${f.by || 'operator'}) · censored` : 'No hydrate detected · censored (not reviewed)' };
  const pe = f?.planning_estimate;
  const allSpectra = (data?.tracks ?? []).flatMap((t) => [
    ...t.indicators.oh_ratio.series.map((p) => ({ id: p.evidence_id, t: p.t, where: t.label })),
    ...t.indicators.co2.series.map((p) => ({ id: p.evidence_id, t: p.t, where: t.label })),
  ]).filter((s, i, a) => a.findIndex((x) => x.id === s.id) === i).sort((a, b) => (a.t ?? 0) - (b.t ?? 0));

  return (
    <Card withBorder p="md" data-testid="onset-card">
      <Group justify="space-between" mb="xs">
        <Title order={5}>Hydrate onset</Title>
        {status && <Badge color={status.color} variant="light" data-testid="onset-status">{status.text}</Badge>}
      </Group>
      {current?.error && <Alert color="red" variant="light">Onset could not be computed ({current.error}).</Alert>}
      {data && data.tracks.length === 0 && <Text size="sm" c="dimmed" data-testid="onset-empty">This run has no Raman spectra with a time yet.</Text>}
      {data && f && c && cap && data.tracks.length > 0 && (
        <Stack gap="sm">
          <SimpleGrid cols={{ base: 2, md: 4 }} spacing="md">
            <Stat testId="onset-time" label="Onset" value={f.found ? fmtTs(f.utc ?? null) : f.outcome === 'inconclusive' ? 'inconclusive' : 'none'}
              sub={f.found ? (f.bracket_from_utc ? `after ${fmtTs(f.bracket_from_utc)}` : undefined)
                : f.outcome === 'inconclusive' ? f.inconclusive_reason : `censored at ${fmtTs(f.censored_at_utc ?? null)}`} />
            {pe ? (
              <Stat testId="onset-induction" label="Induction time — PLANNING ESTIMATE"
                value={pe.induction_s != null ? `≈ ${fmtDuration(pe.induction_s)}` : pe.observed_without_onset_s != null ? `> ${fmtDuration(pe.observed_without_onset_s)}` : '—'}
                sub="declared pressure, not measured: not used in statistics" />
            ) : (
              <Stat testId="onset-induction" label="Induction time (from T ≤ T_eq)"
                value={f.found ? (f.induction_s != null ? fmtDuration(f.induction_s) : '—') : (f.observed_without_onset_s != null ? `> ${fmtDuration(f.observed_without_onset_s)}` : '—')}
                sub={f.found ? (bracketText(f.induction_bracket_s) ?? f.induction_note) : f.outcome === 'inconclusive' ? 'no verified outcome' : 'observed without onset (right-censored)'} />
            )}
            {pe ? (
              <Stat testId="onset-subcooling" label="Subcooling — PLANNING ESTIMATE" value={pe.subcooling_k != null ? `≈ ${fmt(pe.subcooling_k, 2)} K` : '—'}
                sub="no measured subcooling without verified reactor pressure" />
            ) : (
              <Stat testId="onset-subcooling" label="Subcooling at onset (bulk)" value={f.subcooling_k != null ? `${fmt(f.subcooling_k, 2)} K` : '—'}
                sub={f.temperature_c != null ? `${fmt(f.temperature_c, 2)} °C vs T_eq ${fmt(c.t_eq_c, 2)} °C` : undefined} />
            )}
            <Stat testId="onset-capillary" label="Capillary" value={cap.coating_label}
              sub={[cap.registry_id ?? cap.label, cap.cycle ? `use ${cap.cycle}` : null, cap.pore_size_nm ? `${cap.pore_size_nm} nm pores` : null].filter(Boolean).join(' · ') || undefined} />
          </SimpleGrid>
          <Text size="xs" c="dimmed" data-testid="onset-conditions">
            {c.gas ?? c.gas_recorded ?? 'gas not recorded'} at {c.pressure.bar_abs != null ? `${fmt(c.pressure.bar_abs, 1)} bar abs` : 'unknown pressure'} ({c.pressure.source})
            {c.t_eq_c != null ? ` · T_eq ${fmt(c.t_eq_c, 2)} °C (model curve)` : ''}{c.t_enter_utc ? ` · entered the stability zone ${fmtTs(c.t_enter_utc)}` : ''}.
            {c.reasons.length > 0 ? ` No induction time or subcooling: ${c.reasons.join('; ')}.` : ''}
          </Text>
          {c.measured === false && (
            <Alert color="orange" variant="light" p="xs" data-testid="onset-planning-only">
              <Text size="xs">Equilibrium, induction clock and subcooling here are a planning estimate, not measurements: {(c.planning_only_reasons ?? []).join('; ')}.
                The onset itself can still be reviewed. ISCO pump pressure is not reactor pressure.</Text>
            </Alert>
          )}
          {data.confinement && (
            <Text size="xs" data-testid="onset-confinement">
              Pore confinement ({cap.pore_size_nm} nm): T_eq inside the pores is ESTIMATED {fmt(data.confinement.shift_k, 1)} K lower
              (range {fmt(data.confinement.shift_range_k[0], 1)}–{fmt(data.confinement.shift_range_k[1], 1)} K), so subcooling relative to the pores
              would be {f.subcooling_vs_pore_k != null ? `${fmt(f.subcooling_vs_pore_k, 2)} K` : '—'}. Gibbs–Thomson estimate, not a measurement.
            </Text>
          )}
          {f.found && f.source === 'automatic' && (data.auto.flags ?? []).map((fl) => (
            <Alert key={fl} color="yellow" variant="light" p="xs" data-testid="onset-flag"><Text size="xs">{fl}</Text></Alert>
          ))}
          {f.stale && <Alert color="yellow" variant="light" p="xs"><Text size="xs">{f.stale}.</Text></Alert>}
          {(data.settings_changes ?? []).length > 0 && (
            <Alert color="violet" variant="light" p="xs" data-testid="onset-settings-changes">
              <Text size="xs" fw={600}>LabSpec settings changed during this run</Text>
              {(data.settings_changes ?? []).slice(0, 8).map((c) => (
                <Text size="xs" key={`${c.evidence_id}-${c.window}`}>
                  {fmtTs(c.utc)} · {c.location} ({c.window === 'oh' ? 'O–H window' : c.window === 'co2' ? 'CO₂ window' : 'other window'}): {changeText(c.changes)}
                  {c.splits_oh ? ' — O–H spectra before and after are analysed separately' : ''}
                </Text>
              ))}
              {(data.settings_changes ?? []).length > 8 && <Text size="xs">…and {(data.settings_changes ?? []).length - 8} more.</Text>}
              <Text size="xs" c="dimmed">Objective, grating, laser, hole, spectral range and the dark/ICS/denoise corrections change the O–H ratio by themselves, so spectra that differ in them are never compared. ND filter and acquisition time are reported only.</Text>
            </Alert>
          )}
          {!data.auto.found && data.auto.candidate && (
            <Text size="xs" c="dimmed" data-testid="onset-candidate">Candidate at {data.auto.candidate.track}, {fmtTs(data.auto.candidate.utc)}: {data.auto.candidate.note}.</Text>
          )}
          {track && (
            <>
              {ohTracks.length > 1 && (
                <Select size="xs" w={420} label="Location" allowDeselect={false} value={track.key} onChange={(v) => setTrackKey(v)} data-testid="onset-track"
                  data={ohTracks.map((t) => ({ value: t.key, label: `${t.label} (${t.indicators.oh_ratio.n})${t.onset ? ' · onset' : ''}` }))} />
              )}
              <OhPlot track={track} zOn={data.thresholds.z_on} zoneT={c.t_enter}
                t0={c.t_enter ?? Math.min(...track.indicators.oh_ratio.series.map((p) => p.t ?? Infinity))}
                bracket={track.onset?.indicator === 'oh_ratio' && track.onset.t !== null ? [track.onset.bracket_from_t, track.onset.t] : null} />
              <Text size="xs" c="dimmed">
                O–H bonded ratio I(3150)/I(3400) at {track.label}: hollow points are the baseline ({track.indicators.oh_ratio.baseline ?? 'not enough spectra'}).
                The onset is the first spectrum past the threshold that stays past it for {data.thresholds.persist} more; the shaded interval is where the change happened.
                Ice orders the water the same way, so an onset below 0 °C is flagged.
              </Text>
            </>
          )}
          <details>
            <summary><Text span size="xs">Every location ({data.tracks.length})</Text></summary>
            <Table fz="xs" striped mt={4} data-testid="onset-tracks">
              <Table.Thead><Table.Tr><Table.Th>location</Table.Th><Table.Th>spectra</Table.Th><Table.Th>O–H ratio</Table.Th><Table.Th>CO₂ dyad</Table.Th><Table.Th>onset</Table.Th></Table.Tr></Table.Thead>
              <Table.Tbody>
                {data.tracks.map((t) => (
                  <Table.Tr key={t.key}>
                    <Table.Td>{t.label}</Table.Td><Table.Td>{t.n_spectra}</Table.Td><Table.Td>{t.indicators.oh_ratio.status}</Table.Td>
                    <Table.Td>{t.indicators.co2.status}</Table.Td>
                    <Table.Td>{t.onset && t.onset.t !== null ? `${fmtTs(new Date(t.onset.t * 1000).toISOString())} (${t.onset.confidence})` : '—'}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </details>
          <Stack gap={4} data-testid="onset-review">
            <Text size="xs" fw={600}>Review</Text>
            <Group gap="xs" align="flex-end">
              <TextInput size="xs" w={260} placeholder="note (what you saw)" value={note} onChange={(e) => setNote(e.currentTarget.value)} data-testid="onset-note" />
              <Button size="compact-sm" color="green" variant="light" disabled={!canWrite || busy || !data.auto.found} onClick={() => review('confirm')} data-testid="onset-confirm">Confirm automatic onset</Button>
              <Button size="compact-sm" color="red" variant="light" disabled={!canWrite || busy || !data.auto.found} onClick={() => review('reject')} data-testid="onset-reject"
                title="Rejects the automatic candidate. Without a last usable observation the run becomes inconclusive, not censored.">Reject candidate</Button>
              <Button size="compact-sm" color="yellow" variant="light" disabled={!canWrite || busy || !note.trim()} onClick={() => review('inconclusive')} data-testid="onset-inconclusive"
                title="The evidence cannot decide it (give the reason in the note)">Inconclusive</Button>
              {data.review && <Button size="compact-sm" variant="default" disabled={!canWrite || busy} onClick={() => review('clear')} data-testid="onset-clear">Back to automatic</Button>}
            </Group>
            <Group gap="xs" align="flex-end">
              <Select size="xs" w={420} placeholder="first spectrum that shows hydrate" searchable clearable value={setId} onChange={setSetId} data-testid="onset-set-pick"
                data={allSpectra.map((s) => ({ value: s.id, label: `${s.t ? fmtTs(new Date(s.t * 1000).toISOString()) : '—'} · ${s.where}` }))} />
              <Button size="compact-sm" variant="light" disabled={!canWrite || busy || !setId} onClick={() => review('set')} data-testid="onset-set">Set onset here</Button>
            </Group>
            <Group gap="xs" align="flex-end">
              <Select size="xs" w={420} placeholder="last usable observation (e.g. before frost or unusable spectra)" searchable clearable value={lastUsable} onChange={setLastUsable} data-testid="onset-last-usable"
                data={allSpectra.map((s) => ({ value: s.id, label: `${s.t ? fmtTs(new Date(s.t * 1000).toISOString()) : '—'} · ${s.where}` }))} />
              <Button size="compact-sm" color="blue" variant="light" disabled={!canWrite || busy || !lastUsable || !note.trim()} onClick={() => review('no_onset')} data-testid="onset-no-onset"
                title="No onset through this observation: the run is censored here, not at its last spectrum">No onset through here</Button>
            </Group>
            <Text size="xs" c="dimmed">Rejecting a candidate is not the same as no onset: a run is censored only through the last usable observation you name; otherwise it is inconclusive.</Text>
            {reviewErr && <Text size="xs" c="red">{reviewErr}</Text>}
            {data.reviews.length > 0 && (
              <Text size="xs" c="dimmed" data-testid="onset-history">
                {data.reviews.map((r) => `${fmtTs(r.utc)} ${r.actor || 'operator'}: ${r.action}${r.note ? ` (“${r.note}”)` : ''}`).join(' · ')}
              </Text>
            )}
            <Text size="xs" c="dimmed">Reviews are kept with who and when; recomputing never overwrites them. Method {data.auto.method}.</Text>
          </Stack>
        </Stack>
      )}
    </Card>
  );
}
