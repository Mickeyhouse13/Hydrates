/** Run Review, inside the selected run in the Experimental Portal.
 *
 * One time cursor across the run's telemetry, Raman spectra, microscope frames and events: what the reviewer sees at the
 * cursor is what was recorded at that moment. For each outcome (from the run's study plan, or "hydrate onset" for an
 * exploratory run) the reviewer records a verdict with a reason and links to the evidence it rests on. Verdicts are
 * appended, never edited; the automatic onset is shown as a suggestion and is never changed by a review. */
import { useEffect, useMemo, useState } from 'react';
import {
  Alert, Anchor, Badge, Button, Card, Checkbox, Grid, Group, Loader, NativeSelect, Radio, Stack, Table, Text, Textarea, TextInput, Title,
} from '@mantine/core';
import { useSearchParams } from 'react-router-dom';
import { get, postChecked } from '../../utils/api';
import { portalApi } from '../../utils/portalApi';
import { useAuth } from '../../hooks/auth';
import { useSpectrumFile } from '../../hooks/useRunEvidence';
import { SpectrumView } from '../evidence/SpectrumView';
import { fmtTs } from './format';
import { EligibilityCard } from './EligibilityCard';
import { fmtClock, fmtOffset, moments, nearest, step, typicalGap, valueAt } from './reviewLogic';
import type { ReviewAction, ReviewBundle, ReviewLink, ReviewOutcome, Series } from '../../types/runReview';
import type { EvidenceRef } from '../../types/eligibility';

const VERDICT_COLOR: Record<ReviewAction, string> = { onset_confirmed: 'green', no_onset: 'blue', inconclusive: 'yellow', invalid: 'red', candidate_rejected: 'gray' };
const STATUS_TEXT = { not_reviewed: 'Not reviewed', partly_reviewed: 'Partly reviewed', reviewed: 'Reviewed', needs_review: 'Needs review' } as const;
const STATUS_COLOR = { not_reviewed: 'gray', partly_reviewed: 'yellow', reviewed: 'green', needs_review: 'orange' } as const;
const W = 900, L = 70, R = 14;
const TEMP = '#2563eb', PRESS = '#0f766e', SPEC = '#7c3aed', FRAME = '#ea580c', EVENT = '#475569', PURGE = '#0891b2', CURSOR = '#dc2626', GRID = '#e2e8f0', INK = '#64748b', GAP = '#fde68a';
const EXTRA_COLOR: Record<string, string> = { block_temperature: '#4f46e5', humidity: '#0891b2', dew_point: '#9333ea', purge_flow: '#ca8a04' };
const label = (m: Record<string, string> | undefined, k: string | null | undefined) => (k ? m?.[k] ?? k.replace(/_/g, ' ') : '');

export function RunReviewTab({ recKey }: { recKey: string }) {
  const [b, setB] = useState<ReviewBundle | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [params, setParams] = useSearchParams();
  useEffect(() => {
    let alive = true;
    get<ReviewBundle>(`/api/run-review/runs/${encodeURIComponent(recKey)}`)
      .then((d) => {
        if (!alive) return;
        if (!Array.isArray(d?.outcomes) || !d?.axis) { setError('unexpected reply from the server'); return; }
        setB(d); setError(null);
      })
      .catch((e: Error) => { if (alive) setError(e.message); });
    return () => { alive = false; };
  }, [recKey]);

  const fromUrl = Number(params.get('at'));
  const focus = params.get('focus');                     // an evidence id (spectrum, frame or event) to start at, e.g. from an eligibility reason
  const focusT = b && focus ? [...b.spectra, ...b.frames].find((x) => x.id === focus)?.t ?? b.events.find((x) => x.id === focus)?.t ?? null : null;
  const at = b ? (Number.isFinite(fromUrl) && fromUrl > 0 ? fromUrl : focusT ?? b.automatic?.t ?? b.axis.from_t) : null;
  const setAt = (t: number) => { const p = new URLSearchParams(params); p.set('at', t.toFixed(3)); setParams(p, { replace: true }); };

  if (error) return <Alert color="red" variant="light" data-testid="review-error">Run Review could not be loaded: {error}</Alert>;
  if (!b) return <Group gap="xs"><Loader size="sm" /><Text size="sm" c="dimmed">Loading the run's evidence…</Text></Group>;
  const reviewed = b.outcomes.reduce((n, o) => n + (o.history?.length ?? 0), 0);
  const toEvidence = (r: EvidenceRef) => {
    const t = r.kind === 'moment' ? r.t : [...b.spectra, ...b.frames].find((x) => x.id === r.id)?.t ?? b.events.find((x) => x.id === r.id)?.t;
    if (typeof t === 'number') setAt(t);
  };
  if (b.axis.from_t === null || b.axis.to_t === null || at === null) {
    return (
      <Stack gap="md">
        <Alert color="yellow" variant="light" data-testid="review-empty">This run has no timed telemetry, spectra, frames or events to review yet.</Alert>
        <EligibilityCard recKey={recKey} />
      </Stack>
    );
  }
  return (
    <Stack gap="md" data-testid="run-review">
      <Group gap="xs">
        <Badge color={STATUS_COLOR[b.review_status] ?? 'gray'} data-testid="review-status">
          {STATUS_TEXT[b.review_status]}
        </Badge>
        {b.study ? <Badge variant="light" color="indigo" data-testid="review-study">{b.study.id} · {b.study.group}</Badge>
          : <Badge variant="light" color="gray">Exploratory run (no study)</Badge>}
      </Group>
      <Card withBorder p="sm">
        <Timeline b={b} at={at} onAt={setAt} />
        <Text size="xs" c="dimmed" mt={4}>{b.axis.clock} Click the chart or a marker to move the cursor; ←/→ step between observations.</Text>
        <Untimed b={b} />
        <Sources b={b} />
      </Card>
      <Grid gap="md">
        <Grid.Col span={{ base: 12, lg: 6 }}><AtCursor b={b} at={at} recKey={recKey} /></Grid.Col>
        <Grid.Col span={{ base: 12, lg: 6 }}>
          <Stack gap="md">
            <EligibilityCard recKey={recKey} refresh={reviewed} onEvidence={toEvidence} />
            <Suggestion b={b} onAt={setAt} />
            {b.outcomes.map((o) => <OutcomeCard key={o.name} b={b} o={o} at={at} recKey={recKey} onSaved={setB} />)}
          </Stack>
        </Grid.Col>
      </Grid>
    </Stack>
  );
}

/** Temperature and reactor pressure in their own panels (one axis each), with lanes for spectra, frames and events and a
 *  cursor through all of them. */
function Timeline({ b, at, onAt }: { b: ReviewBundle; at: number; onAt: (t: number) => void }) {
  const t0 = b.axis.from_t!, t1 = Math.max(b.axis.to_t!, t0 + 1);
  const x = (t: number) => L + ((t - t0) / (t1 - t0)) * (W - L - R);
  const tOf = (px: number) => t0 + ((px - L) / (W - L - R)) * (t1 - t0);
  const ms = useMemo(() => moments(b), [b]);
  const press = b.series.pressure.points.length > 0;
  const panels: { key: string; s: Series; color: string; h: number }[] = [
    { key: 'temperature', s: b.series.temperature, color: TEMP, h: 110 }, ...(press ? [{ key: 'pressure', s: b.series.pressure, color: PRESS, h: 70 }] : []),
    ...(b.series.extra ?? []).map((x) => ({ key: x.key, s: x as Series, color: EXTRA_COLOR[x.key] ?? INK, h: 50 })),
  ];
  const purge = b.events.filter((e) => e.category === 'purge');
  const lanes: { key: string; label: string; color: string; items: { id: string; t: number }[] }[] = [
    { key: 'spectra', label: 'Spectra', color: SPEC, items: b.spectra.filter((s) => s.t !== null) as { id: string; t: number }[] },
    { key: 'frames', label: 'Frames', color: FRAME, items: b.frames.filter((s) => s.t !== null) as { id: string; t: number }[] },
    ...(purge.length ? [{ key: 'purge', label: 'Purge', color: PURGE, items: purge }] : []),
    { key: 'events', label: 'Events', color: EVENT, items: b.events.filter((e) => e.category !== 'purge') },
  ];
  let y = 6;
  const layout = panels.map((p) => { const top = y; y += p.h + 10; return { ...p, top }; });
  const laneTop = y;
  const H = laneTop + lanes.length * 22 + 22;
  const t0run = b.axis.run_start_t ?? t0;
  const ticks = Array.from({ length: 6 }, (_, i) => t0 + (i / 5) * (t1 - t0));
  const pick = (e: React.MouseEvent<SVGSVGElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - box.left) / box.width) * W;
    const t = tOf(px);
    const snap = ms.find((m) => Math.abs(x(m) - px) < 6);                 // a click on a marker lands on that marker
    onAt(Math.min(t1, Math.max(t0, snap ?? t)));
  };
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" tabIndex={0} data-testid="review-timeline" data-cursor={at.toFixed(3)}
      aria-label={`Run timeline. Cursor at ${fmtClock(at)} UTC. Use the left and right arrow keys to step between observations.`}
      onClick={pick} onKeyDown={(e) => {
        if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') { e.preventDefault(); onAt(step(ms, at, e.key === 'ArrowRight' ? 1 : -1)); }
      }} style={{ cursor: 'crosshair', outline: 'none' }}>
      {layout.map((p) => {
        const vs = p.s.points.map(([, v]) => v);
        const lo = vs.length ? Math.min(...vs) : 0, hi = vs.length ? Math.max(...vs) : 1, pad = (hi - lo) * 0.1 || 0.5;
        const yv = (v: number) => p.top + p.h - ((v - (lo - pad)) / (hi - lo + 2 * pad)) * p.h;
        const gapStarts = new Set((p.s.gaps ?? []).map(([a]) => a));
        const d = p.s.points.map(([t, v], i) => `${i && !gapStarts.has(p.s.points[i - 1][0]) ? 'L' : 'M'}${x(t).toFixed(1)},${yv(v).toFixed(1)}`).join('');
        return (
          <g key={p.key} data-testid={`review-panel-${p.key}`}>
            <rect x={L} y={p.top} width={W - L - R} height={p.h} fill="none" stroke={GRID} />
            {(p.s.gaps ?? []).map(([a, z]) => (
              <rect key={a} x={x(a)} y={p.top} width={Math.max(x(z) - x(a), 1)} height={p.h} fill={GAP} opacity={0.5} data-testid="review-gap">
                <title>{`No valid ${p.s.label ?? p.key} reading from ${fmtClock(a)} to ${fmtClock(z)} UTC`}</title>
              </rect>
            ))}
            <text x={L - 6} y={p.top + 10} fontSize={10} textAnchor="end" fill={INK}>{(hi + pad).toFixed(1)}</text>
            <text x={L - 6} y={p.top + p.h} fontSize={10} textAnchor="end" fill={INK}>{(lo - pad).toFixed(1)}</text>
            <text x={L + 4} y={p.top + 11} fontSize={10} fill={INK}>{p.s.label ?? p.key} ({p.s.unit})</text>
            {p.s.kind === 'readings' ? p.s.points.map(([t, v]) => (
              <circle key={t} cx={x(t)} cy={yv(v)} r={4} fill={p.color} stroke="var(--mantine-color-body)" strokeWidth={1} data-testid="review-reading"><title>{`${v.toFixed(2)} bar abs, read by eye at ${fmtClock(t)} UTC`}</title></circle>
            )) : vs.length ? <path d={d} fill="none" stroke={p.color} strokeWidth={2} />
              : <text x={(L + W) / 2} y={p.top + p.h / 2} fontSize={11} textAnchor="middle" fill={INK}>No readings recorded</text>}
          </g>
        );
      })}
      {lanes.map((ln, i) => {
        const ly = laneTop + i * 22;
        return (
          <g key={ln.key} data-testid={`review-lane-${ln.key}`} data-count={ln.items.length}>
            <text x={L - 6} y={ly + 13} fontSize={10} textAnchor="end" fill={INK}>{ln.label}</text>
            <line x1={L} x2={W - R} y1={ly + 9} y2={ly + 9} stroke={GRID} />
            {ln.items.map((it) => (
              <rect key={it.id} x={x(it.t) - 3} y={ly + 2} width={6} height={14} rx={1} fill={ln.color}>
                <title>{`${ln.label.replace(/s$/, '')} ${'label' in it ? (it as { label: string }).label : it.id} at ${fmtClock(it.t)} UTC`}</title>
              </rect>
            ))}
          </g>
        );
      })}
      {ticks.map((t) => (
        <text key={t} x={x(t)} y={H - 4} fontSize={10} textAnchor="middle" fill={INK}>{tickLabel(t - t0run, t1 - t0)}</text>
      ))}
      <line x1={x(at)} x2={x(at)} y1={2} y2={H - 16} stroke={CURSOR} strokeWidth={2} data-testid="review-cursor" />
      <text x={Math.min(x(at) + 4, W - 70)} y={laneTop - 2} fontSize={10} fill={CURSOR}>{fmtClock(at)}</text>
    </svg>
  );
}

/** Run time for an axis label: seconds for a short run, minutes otherwise. */
function tickLabel(s: number, span: number): string {
  if (span < 120) return `${s.toFixed(span < 5 ? 1 : 0)} s`;
  return `${(s / 60).toFixed(span < 1200 ? 1 : 0)} min`;
}

/** Observations saved with the run but without an acquisition time cannot be placed on the axis: say so, never hide them. */
function Untimed({ b }: { b: ReviewBundle }) {
  const sp = b.spectra.filter((s) => s.t === null), fr = b.frames.filter((f) => f.t === null);
  if (!sp.length && !fr.length) return null;
  const n = (k: number, one: string) => `${k} ${one}${k === 1 ? '' : 's'}`;
  return (
    <Text size="xs" c="orange" mt={2} data-testid="review-untimed">
      Not on the axis (no acquisition time recorded): {[sp.length ? n(sp.length, 'spectrum').replace('spectrums', 'spectra') : '', fr.length ? n(fr.length, 'frame') : ''].filter(Boolean).join(' and ')}
      {' '}({[...sp, ...fr].map((x) => x.id).join(', ')}). They can still be opened on the Evidence tab, but cannot place a verdict.
    </Text>
  );
}

/** The time basis of each evidence source, so a reviewer knows what each mark on the axis means. */
function Sources({ b }: { b: ReviewBundle }) {
  if (!b.sources?.length) return null;
  return (
    <Table fz="xs" verticalSpacing={1} mt={6} data-testid="review-sources">
      <Table.Thead><Table.Tr><Table.Th>Source</Table.Th><Table.Th>Time basis</Table.Th></Table.Tr></Table.Thead>
      <Table.Tbody>
        {b.sources.map((s) => (
          <Table.Tr key={s.source}><Table.Td>{s.label}</Table.Td>
            <Table.Td>{s.bases.length ? s.bases.map((x) => `${x.basis} (${x.n})`).join(' · ') : 'none recorded'}{s.gaps ? ` · ${s.gaps} gap${s.gaps === 1 ? '' : 's'} shaded` : ''}</Table.Td></Table.Tr>
        ))}
      </Table.Tbody>
    </Table>
  );
}

function AtCursor({ b, at, recKey }: { b: ReviewBundle; at: number; recKey: string }) {
  const temp = valueAt(b.series.temperature.points, at, typicalGap(b.series.temperature.points));
  const press = valueAt(b.series.pressure.points, at, typicalGap(b.series.pressure.points));
  const sp = nearest(b.spectra, at);
  const fr = nearest(b.frames, at);
  const evs = b.events.filter((e) => Math.abs(e.t - at) <= 120);
  const spectrum = useSpectrumFile(recKey, sp ? sp.item.file : null);
  return (
    <Card withBorder data-testid="review-at-cursor">
      <Title order={5} mb="xs">At the cursor: {fmtClock(at)} UTC</Title>
      <Table withRowBorders={false} verticalSpacing={2} fz="sm">
        <Table.Tbody>
          <Table.Tr><Table.Td c="dimmed" w={150}>{b.series.temperature.label ?? 'Temperature'}</Table.Td>
            <Table.Td data-testid="cursor-temperature">{temp ? `${temp.value.toFixed(2)} °C (${fmtOffset(temp.dt)})` : 'no reading at this time'}</Table.Td></Table.Tr>
          <Table.Tr><Table.Td c="dimmed">Reactor pressure</Table.Td>
            <Table.Td data-testid="cursor-pressure">{press ? `${press.value.toFixed(2)} bar (${fmtOffset(press.dt)})${b.series.pressure.kind === 'readings' ? `, gauge read by eye${b.series.pressure.reference_only?.length ? ', for reference only' : ''}` : ''}` : b.series.pressure.points.length ? 'no reading at this time' : 'not recorded'}</Table.Td></Table.Tr>
          {(b.series.extra ?? []).map((xs) => {
            const v = valueAt(xs.points, at, typicalGap(xs.points));
            return <Table.Tr key={xs.key}><Table.Td c="dimmed">{xs.label}</Table.Td><Table.Td data-testid={`cursor-${xs.key}`}>{v ? `${v.value.toFixed(2)} ${xs.unit} (${fmtOffset(v.dt)})` : 'no reading at this time'}</Table.Td></Table.Tr>;
          })}
          <Table.Tr><Table.Td c="dimmed">Nearest spectrum</Table.Td>
            <Table.Td data-testid="cursor-spectrum">{sp ? `${sp.item.id} (${fmtOffset(sp.dt)})${sp.item.arrival_time_only ? ' · timed by file arrival only' : ''}` : 'none'}</Table.Td></Table.Tr>
          <Table.Tr><Table.Td c="dimmed">Nearest frame</Table.Td>
            <Table.Td data-testid="cursor-frame">{fr ? `${fr.item.id} (${fmtOffset(fr.dt)})` : 'none'}</Table.Td></Table.Tr>
          <Table.Tr><Table.Td c="dimmed">Events within 2 min</Table.Td>
            <Table.Td data-testid="cursor-events">{evs.length ? evs.map((e) => `${e.label} (${fmtOffset(e.t - at)})`).join(' · ') : 'none'}</Table.Td></Table.Tr>
        </Table.Tbody>
      </Table>
      {sp && (spectrum.loading ? <Loader size="xs" mt="xs" /> : spectrum.data
        ? <div data-testid="cursor-spectrum-plot"><SpectrumView raw={{ x: spectrum.data.x, y: spectrum.data.y }} view="raw" markers={[]} showReference={false} /></div>
        : <Text size="xs" c="dimmed">The spectrum file could not be read.</Text>)}
      {fr && <img src={portalApi.evidenceUrl(recKey, fr.item.file)} alt={`Microscope frame ${fr.item.id}`} style={{ width: '100%', borderRadius: 4, marginTop: 8 }} data-testid="cursor-frame-image" />}
    </Card>
  );
}

function Suggestion({ b, onAt }: { b: ReviewBundle; onAt: (t: number) => void }) {
  const a = b.automatic;
  if (!a) return null;
  return (
    <Alert color="gray" variant="light" title="Automatic onset (a suggestion only)" data-testid="review-suggestion">
      {!a.available ? <Text size="xs">{a.reason}</Text> : a.found ? (
        <Stack gap={4}>
          <Text size="xs">Found at {fmtTs(a.utc!)} in {a.evidence_id} ({a.confidence}); bracket from {a.bracket_from_utc ? fmtTs(a.bracket_from_utc) : 'the start'}.</Text>
          {(a.flags ?? []).map((f) => <Text size="xs" c="orange" key={f}>{f}</Text>)}
          <Anchor size="xs" component="button" onClick={() => onAt(a.t!)} data-testid="jump-automatic">Move the cursor there</Anchor>
        </Stack>
      ) : <Text size="xs">No onset found{a.last_spectrum_utc ? ` through ${fmtTs(a.last_spectrum_utc)}` : ''}.{a.candidate ? ` ${a.candidate.note}.` : ''}</Text>}
    </Alert>
  );
}

function linkText(l: ReviewLink, b: ReviewBundle): string {
  if (l.kind === 'moment') return `moment ${l.t !== undefined ? fmtClock(l.t) : ''}${l.label ? ` (${l.label})` : ''}`;
  if (l.kind === 'event') return `event ${b.events.find((e) => e.id === l.id)?.label ?? l.id}`;
  return `${l.kind} ${l.id}`;
}

function OutcomeCard({ b, o, at, recKey, onSaved }: { b: ReviewBundle; o: ReviewOutcome; at: number; recKey: string; onSaved: (b: ReviewBundle) => void }) {
  const { canWrite } = useAuth();
  const [verdict, setVerdict] = useState<ReviewAction | null>(null);
  const [reason, setReason] = useState('');
  const [links, setLinks] = useState<ReviewLink[]>([]);
  const [placed, setPlaced] = useState<string>('');
  const [negative, setNegative] = useState<string>('');
  const [detection, setDetection] = useState('');
  const [confidence, setConfidence] = useState('');
  const [method, setMethod] = useState('');
  const [category, setCategory] = useState('');
  const [affects, setAffects] = useState<string[]>([]);
  const [confirmNo, setConfirmNo] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const ch = b.choices;
  const observations = [...b.spectra.map((s) => ({ ...s, kind: 'spectrum' as const })), ...b.frames.map((f) => ({ ...f, kind: 'frame' as const }))]
    .filter((x) => x.t !== null).sort((p, q) => p.t! - q.t!);
  const sp = nearest(b.spectra, at), fr = nearest(b.frames, at), ev = nearest(b.events, at);
  const add = (l: ReviewLink) => setLinks((cur) => (cur.some((c) => c.kind === l.kind && c.id === l.id && c.t === l.t) ? cur : [...cur, l]));
  const atObs = nearest(observations, at)?.item.id ?? '';
  const place = placed || atObs;
  const placeT = observations.find((x) => x.id === place)?.t ?? null;
  const obsOptions = (filter?: (t: number) => boolean) => observations.filter((x) => !filter || filter(x.t!))
    .map((x) => ({ value: x.id, label: `${x.kind} ${x.id} · ${fmtClock(x.t!)}${x.arrival_time_only ? ' (arrival time)' : ''}` }));
  const missing: string[] = [];
  if (!verdict) missing.push('a verdict');
  if (!reason.trim()) missing.push('a reason');
  if (links.length === 0 && verdict !== 'onset_confirmed' && verdict !== 'no_onset' && verdict !== 'candidate_rejected') missing.push('a link to the evidence');
  if (verdict === 'onset_confirmed' && (!detection || !confidence || !method.trim())) missing.push('how it was detected, the confidence and the method');
  if (verdict === 'no_onset' && !confirmNo) missing.push('the explicit confirmation');
  if (verdict === 'inconclusive' && !category) missing.push('what made it inconclusive');
  if (verdict === 'invalid' && affects.length === 0) missing.push('the analyses it affects');
  const reset = () => { setVerdict(null); setReason(''); setLinks([]); setPlaced(''); setNegative(''); setDetection(''); setConfidence(''); setMethod(''); setCategory(''); setAffects([]); setConfirmNo(false); };
  const save = async () => {
    setBusy(true); setError(null);
    try {
      const body: Record<string, unknown> = { outcome: o.name, verdict, reason, links };
      if (verdict === 'onset_confirmed') Object.assign(body, { onset_observation: place, last_negative_observation: negative || null, detection, confidence, method });
      if (verdict === 'no_onset') Object.assign(body, { last_usable_observation: place, confirm_no_onset: confirmNo });
      if (verdict === 'inconclusive') body.category = category;
      if (verdict === 'invalid') body.affects = affects;
      if (verdict === 'candidate_rejected') Object.assign(body, { candidate_observation: place, category: category || null });
      const r = await postChecked<ReviewBundle>(`/api/run-review/runs/${encodeURIComponent(recKey)}/outcomes`, body);
      onSaved(r); reset();
    } catch (e) { setError((e as Error).message); }
    setBusy(false);
  };
  const cur = o.current;
  const actions = { ...b.verdicts, ...(b.actions ?? {}) } as Record<ReviewAction, string>;
  return (
    <Card withBorder data-testid={`outcome-${o.name}`}>
      <Group justify="space-between" mb={4}>
        <Title order={5}>Outcome: {o.name}</Title>
        {cur ? <Badge color={(o.needs_review?.length ? 'orange' : VERDICT_COLOR[cur.verdict])} data-testid="outcome-current">{actions[cur.verdict]}{o.needs_review?.length ? ' · needs review' : ''}</Badge>
          : <Badge color="gray" variant="light" data-testid="outcome-current">not reviewed</Badge>}
      </Group>
      {cur && (
        <Stack gap={2} mb="xs">
          <Text size="xs">“{cur.reason}” · {cur.actor ?? 'reviewer'}, {fmtTs(cur.utc)}{cur.revision ? ` · revision ${cur.revision}` : ''}</Text>
          {cur.detection && <Text size="xs">{label(ch?.detection, cur.detection)} · {label(ch?.confidence, cur.confidence)} confidence · method: {cur.method}</Text>}
          {cur.bracket && <Text size="xs" data-testid="outcome-bracket">Onset between {cur.bracket.from_utc ? fmtTs(cur.bracket.from_utc) : 'an unknown lower bound'} and {cur.bracket.to_utc ? fmtTs(cur.bracket.to_utc) : '—'} ({cur.bracket.note}).</Text>}
          {cur.censored_at && <Text size="xs">Censored at {cur.censored_at.utc ? fmtTs(cur.censored_at.utc) : '—'}{cur.censored_at.evidence ? ` (${cur.censored_at.evidence.kind} ${cur.censored_at.evidence.id})` : ''}: no onset through the last usable observation.</Text>}
          {cur.category && <Text size="xs">Category: {label(ch?.inconclusive, cur.category)}</Text>}
          {cur.affects && <Text size="xs">Affects: {cur.affects.map((x) => label(ch?.affects, x)).join(', ')}</Text>}
          {(cur.onset_observation?.arrival_time_only || cur.last_usable_observation?.arrival_time_only) && <Text size="xs" c="orange">Placed by a file's arrival time, not its acquisition time.</Text>}
          <Text size="xs" c="dimmed">Evidence: {cur.links.map((l) => linkText(l, b)).join(' · ')}</Text>
        </Stack>
      )}
      {o.needs_review && o.needs_review.length > 0 && (
        <Alert color="orange" variant="light" p="xs" mb="xs" data-testid="outcome-needs-review">
          <Text size="xs">Needs review: recorded under earlier review rules and lacks {o.needs_review.join('; ')}. The record stays as it was; record a new verdict to complete it.</Text>
        </Alert>
      )}
      {o.rejections && o.rejections.length > 0 && (
        <Text size="xs" c="dimmed" mb={4} data-testid="outcome-rejections">
          Rejected automatic candidate{o.rejections.length > 1 ? 's' : ''}: {o.rejections.map((r) => `${r.candidate_observation?.id ?? ''} (${r.category ? label(ch?.inconclusive, r.category) + ': ' : ''}${r.reason})`).join(' · ')}.
          {!cur && ' A rejected candidate is not an outcome: record a verdict before the run counts as censored.'}
        </Text>
      )}
      {o.restrictions && (!cur || cur.verdict !== 'invalid') && (
        <Text size="xs" c="red.8" mb={4}>Invalid for {o.restrictions.affects.map((x) => label(ch?.affects, x)).join(', ')}: {o.restrictions.record.reason}</Text>
      )}
      <Text size="xs" c="dimmed" mb={6}>Requires: {o.evidence.map((e) => e.replace('_', ' ')).join(', ')}</Text>
      {canWrite && (
        <Stack gap="xs">
          <Radio.Group value={verdict ?? ''} onChange={(v) => setVerdict(v as ReviewAction)} label={cur ? 'New review record (the current one stays in the history)' : 'Review record'}>
            <Stack gap={4} mt={4}>
              {(Object.keys(actions) as ReviewAction[]).map((v) => <Radio key={v} value={v} label={actions[v]} data-testid={`verdict-${v}`} />)}
            </Stack>
          </Radio.Group>
          {(verdict === 'onset_confirmed' || verdict === 'no_onset' || verdict === 'candidate_rejected') && (
            <NativeSelect label={verdict === 'onset_confirmed' ? 'First positive observation' : verdict === 'no_onset' ? 'Last usable observation' : 'The rejected candidate'}
              data-testid="verdict-place" value={place} onChange={(e) => setPlaced(e.currentTarget.value)} data={obsOptions()} />
          )}
          {verdict === 'onset_confirmed' && (
            <>
              <NativeSelect label="Last usable negative observation (leave empty when unknown: the lower bound then stays unknown)" data-testid="verdict-negative"
                value={negative} onChange={(e) => setNegative(e.currentTarget.value)}
                data={[{ value: '', label: '— unknown —' }, ...obsOptions((t) => placeT !== null && t < placeT)]} />
              <NativeSelect label="Detected by" data-testid="verdict-detection" value={detection} onChange={(e) => setDetection(e.currentTarget.value)}
                data={[{ value: '', label: 'choose…' }, ...Object.entries(ch?.detection ?? {}).map(([value, l]) => ({ value, label: l }))]} />
              <Group grow>
                <NativeSelect label="Confidence" data-testid="verdict-confidence" value={confidence} onChange={(e) => setConfidence(e.currentTarget.value)}
                  data={[{ value: '', label: 'choose…' }, ...Object.entries(ch?.confidence ?? {}).map(([value, l]) => ({ value, label: l }))]} />
                <TextInput label="Method" placeholder="e.g. O-H band ratio rises and stays" data-testid="verdict-method" value={method} onChange={(e) => setMethod(e.currentTarget.value)} />
              </Group>
            </>
          )}
          {verdict === 'no_onset' && (
            <Checkbox size="xs" checked={confirmNo} onChange={(e) => setConfirmNo(e.currentTarget.checked)} data-testid="verdict-confirm-no-onset"
              label="I confirm no onset was seen through this last usable observation (the run is right-censored there)" />
          )}
          {(verdict === 'inconclusive' || verdict === 'candidate_rejected') && (
            <NativeSelect label={verdict === 'inconclusive' ? 'What made it inconclusive' : 'Why the candidate is rejected (optional)'} data-testid="verdict-category"
              value={category} onChange={(e) => setCategory(e.currentTarget.value)}
              data={[{ value: '', label: 'choose…' }, ...Object.entries(ch?.inconclusive ?? {}).map(([value, l]) => ({ value, label: l }))]} />
          )}
          {verdict === 'candidate_rejected' && <Text size="xs" c="dimmed">Rejecting a candidate is its own record. The run is not right-censored until a separate no-onset verdict says so.</Text>}
          {verdict === 'invalid' && (
            <Checkbox.Group label="Invalid for (the run stays available for the others)" value={affects} onChange={setAffects} data-testid="verdict-affects">
              <Stack gap={2} mt={4}>{Object.entries(ch?.affects ?? {}).map(([value, l]) => <Checkbox key={value} size="xs" value={value} label={l} />)}</Stack>
            </Checkbox.Group>
          )}
          <Textarea label="Reason" autosize minRows={2} value={reason} onChange={(e) => setReason(e.currentTarget.value)} data-testid="verdict-reason" />
          <Group gap={6}>
            <Button size="compact-xs" variant="light" disabled={!sp} onClick={() => sp && add({ kind: 'spectrum', id: sp.item.id })} data-testid="link-spectrum">Link spectrum at cursor</Button>
            <Button size="compact-xs" variant="light" disabled={!fr} onClick={() => fr && add({ kind: 'frame', id: fr.item.id })} data-testid="link-frame">Link frame at cursor</Button>
            <Button size="compact-xs" variant="light" disabled={!ev} onClick={() => ev && add({ kind: 'event', id: ev.item.id })} data-testid="link-event">Link nearest event</Button>
            <Button size="compact-xs" variant="light" onClick={() => add({ kind: 'moment', t: at, label: 'telemetry' })} data-testid="link-moment">Link this moment</Button>
          </Group>
          {links.length > 0 && (
            <Group gap={4} data-testid="verdict-links">
              {links.map((l, i) => (
                <Badge key={i} variant="outline" rightSection={<Anchor size="xs" component="button" aria-label="Remove link" onClick={() => setLinks(links.filter((_, n) => n !== i))}>×</Anchor>}>
                  {linkText(l, b)}
                </Badge>
              ))}
            </Group>
          )}
          {error && <Alert color="red" variant="light" p="xs" data-testid="verdict-error"><Text size="xs">{error}</Text></Alert>}
          <Button size="compact-sm" onClick={save} loading={busy} disabled={missing.length > 0} data-testid="verdict-save">Record</Button>
          {missing.length > 0 && <Text size="xs" c="dimmed">Still needed: {missing.join(', ')}. The placing observations are linked automatically.</Text>}
        </Stack>
      )}
      {o.history.length > 1 && (
        <Text size="xs" c="dimmed" mt="xs" data-testid="outcome-history">
          History: {o.history.map((h) => `r${h.revision ?? '?'} ${fmtTs(h.utc)} ${actions[h.verdict] ?? h.verdict} (${h.actor ?? 'reviewer'})`).join(' → ')}
        </Text>
      )}
    </Card>
  );
}
