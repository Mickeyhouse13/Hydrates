/** Reactor Map for a saved run. It opens on the stage revision the run actually used and draws that revision's measured parts on ONE
 *  axis along the capillary (0 = upstream edge of the cooled block, flow to the right): the cooled length, the capillary, its fittings
 *  and the block temperature probe, each measured from the revision's own CAD file. The run's microscope field of view, Raman spots and
 *  other sensors are operator-entered; those measured from the same datum are drawn on the axis, others are listed but not drawn.
 *  A marker linked to saved evidence opens it when clicked. The run's front and onset marks and its spectra are drawn where the record
 *  establishes their position; whatever has no known position is listed as unknown, with the reason. */
import { useCallback, useEffect, useState } from 'react';
import { Alert, Anchor, Badge, Button, Card, Checkbox, Group, NativeSelect, NumberInput, SegmentedControl, Stack, Text, TextInput } from '@mantine/core';
import { Link, useNavigate } from 'react-router-dom';
import { portalApi } from '../utils/portalApi';
import type { LocationKind, MappedObservation, PortalEvidence, ReactorLocation, ReactorMapRecord, StageFeature } from '../types/portal';

const rid = () => (crypto.randomUUID ? crypto.randomUUID() : `r-${Date.now()}-${Math.random()}`);
const KIND: Record<LocationKind, string> = { viewing_window: 'Microscope field of view', raman_spot: 'Raman spot', sensor: 'Sensor' };
const COLOR: Record<LocationKind, string> = { viewing_window: '#1c7ed6', raman_spot: '#e8590c', sensor: '#2b8a3e' };
const OBS_COLOR: Record<MappedObservation['kind'], string> = { front_position: '#0b7285', candidate_onset: '#f08c00', spectrum: '#e8590c' };
const DIRECTION = { with_flow: 'with the flow', against_flow: 'against the flow' } as const;
const W = 760, L = 40, R = 20;

/** The field of view with a margin: where the marks and spots are too close together to tell apart on the whole stage. */
function viewRange(locs: ReactorLocation[], obs: MappedObservation[]): [number, number] | null {
  const w = locs.filter((l) => l.kind === 'viewing_window').at(-1);
  if (!w) return null;
  const half = (w.width_mm ?? 2) / 2;
  const v = [w.x_mm - half, w.x_mm + half, ...locs.filter((l) => l.kind === 'raman_spot').map((l) => l.x_mm), ...obs.map((o) => o.x_mm as number)]
    .filter((x) => Math.abs(x - w.x_mm) <= half * 3);
  const lo = Math.min(...v), hi = Math.max(...v), pad = (hi - lo) * 0.1;
  return [lo - pad, hi + pad];
}

function axisRange(features: StageFeature[], locs: ReactorLocation[]): [number, number] {
  const v = [0, 1, ...features.flatMap((f) => [f.from_mm, f.to_mm, f.at_mm].filter((x): x is number => x != null)),
    ...locs.flatMap((l) => [l.x_mm - (l.width_mm ?? 0) / 2, l.x_mm + (l.width_mm ?? 0) / 2])];
  const lo = Math.min(...v), hi = Math.max(...v);
  const pad = (hi - lo) * 0.03 || 1;
  return [lo - pad, hi + pad];
}

function ticks(lo: number, hi: number): number[] {
  const step = [0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 25, 50, 100].find((s) => (hi - lo) / s <= 10) ?? 200;
  const out: number[] = [];
  for (let k = Math.ceil(lo / step); k * step <= hi; k++) out.push(Number((k * step).toFixed(3)));
  return out;
}

export function RunStageMap({ runKey }: { runKey: string | null }) {
  const navigate = useNavigate();
  const [rec, setRec] = useState<ReactorMapRecord | null>(null);
  const [evidence, setEvidence] = useState<PortalEvidence[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [kind, setKind] = useState<LocationKind>('viewing_window');
  const [label, setLabel] = useState('');
  const [onAxis, setOnAxis] = useState(true);
  const [ref, setRef] = useState('');
  const [x, setX] = useState<number | string>('');
  const [w, setW] = useState<number | string>('');
  const [chan, setChan] = useState('');
  const [ev, setEv] = useState<string>('');
  const [picked, setPicked] = useState<number | null>(null);
  const [dir, setDir] = useState<string>('');
  const [unc, setUnc] = useState<number | string>('');
  const [correcting, setCorrecting] = useState<ReactorLocation | null>(null);
  const [zoom, setZoom] = useState<'stage' | 'view'>('stage');

  const reload = useCallback(() => {
    if (!runKey) return;
    void portalApi.reactorMap(runKey).then((r) => { if (r.ok) setRec(r.data); });
    void portalApi.evidence(runKey).then((r) => { if (r.ok) setEvidence(r.data.evidence); });
  }, [runKey]);
  useEffect(() => { reload(); }, [reload]);
  // a kind of evidence that fits the entry: a field of view is linked to a frame, a Raman spot to a spectrum
  const linkable = evidence.filter((e) => (kind === 'viewing_window' ? e.kind === 'image' : kind === 'raman_spot' ? e.kind === 'raman' : true));

  if (!runKey) return <Alert color="gray" variant="light" data-testid="run-map-none">Open a saved run to see its stage. The map opens on the stage revision that run used; locations are saved with the run, not on this page.</Alert>;
  const geo = rec?.geometry;
  const features = geo?.available ? geo.features : [];
  const shown = (rec?.locations ?? []).filter((l) => !l.superseded);
  const drawn = shown.filter((l) => l.on_axis && geo?.available);
  const listed = shown.filter((l) => !(l.on_axis && geo?.available));
  const obs = rec?.observations ?? [];
  const placed = geo?.available ? obs.filter((o) => o.x_mm !== null).sort((a, b) => a.x_mm! - b.x_mm!) : [];
  const unplaced = obs.filter((o) => o.x_mm === null);
  const reasons = [...new Map(unplaced.map((o) => [`${o.label}|${o.reason}`, { o, n: unplaced.filter((u) => u.label === o.label && u.reason === o.reason).length }])).values()];
  const close = viewRange(drawn, placed);
  const [lo, hi] = zoom === 'view' && close ? close : axisRange(features, drawn);
  const px = (v: number) => L + ((v - lo) / (hi - lo)) * (W - L - R);
  const span = (id: string) => features.find((f) => f.id === id);
  const cooled = span('cooled_length'), cap = span('capillary');
  const axisY = 70;
  const open = (l: ReactorLocation) => { if (l.open_link) navigate(l.open_link); else setPicked(l.id); };
  const useAxis = onAxis && !!geo?.available;

  const save = async () => {
    setErr(null);
    const body: Record<string, unknown> = { request_id: rid(), kind, label, x_mm: x === '' ? null : Number(x), evidence_id: ev || undefined };
    if (useAxis) body.on_stage_axis = true; else body.reference = ref;
    if (unc !== '') body.uncertainty_mm = Number(unc);
    if (correcting) body.supersedes = correcting.id;
    if (kind === 'viewing_window') { if (w !== '') body.width_mm = Number(w); if (dir) body.image_direction = dir; }
    if (kind === 'sensor') body.channel = chan;
    const r = await portalApi.addLocation(runKey, body);
    if (!r.ok) setErr(r.error.error); else { setLabel(''); setCorrecting(null); reload(); }
  };
  const correct = (l: ReactorLocation) => {
    setCorrecting(l); setKind(l.kind); setLabel(l.label); setX(l.x_mm); setUnc(l.uncertainty_mm ?? ''); setChan(l.channel ?? ''); setEv(l.evidence_id ?? '');
    setOnAxis(!!l.on_axis); setRef(l.on_axis ? '' : l.reference); setDir(l.image_direction ?? ''); setErr(null);
    setW(l.width_mm && (!l.size_basis || l.size_basis === 'operator-entered') ? l.width_mm : '');            // a size taken from the frame is taken from it again
  };

  return (
    <Card withBorder p="sm" data-testid="run-map">
      <Stack gap="sm">
        <Group justify="space-between">
          <Text fw={600} size="sm">Stage of this run{rec?.run_serial ? ` · ${rec.run_serial}` : ''}</Text>
          <Badge variant="light" color="blue">the revision the run used</Badge>
        </Group>
        {rec?.stage_revision
          ? <Text size="xs" data-testid="run-map-revision">Stage revision {rec.stage_revision.label} · {rec.stage_revision.id} · {rec.stage_revision.n_files} files · {rec.stage_revision.status}{geo?.source ? ` · geometry ${geo.source}` : ''}</Text>
          : <Text size="xs" c="dimmed" data-testid="run-map-revision">This run did not use a stage configuration, so no stage revision is recorded.</Text>}
        {geo && !geo.available && rec?.stage_revision && <Alert color="yellow" variant="light" p="xs" data-testid="run-map-no-geometry">{geo.reason}</Alert>}
        {geo?.available && close && <SegmentedControl size="xs" value={zoom} onChange={(v) => setZoom(v as 'stage' | 'view')} data-testid="run-map-zoom" style={{ alignSelf: 'flex-start' }}
          data={[{ value: 'stage', label: 'Whole stage' }, { value: 'view', label: 'Field of view' }]} />}
        {geo?.available && (
          <svg viewBox={`0 0 ${W} 150`} width="100%" role="img" aria-label="Stage parts and run locations on one axis along the capillary" data-testid="run-map-svg">
            <defs><clipPath id="run-map-clip"><rect x={L} y={0} width={W - L - R} height={124} /></clipPath></defs>
            <g clipPath="url(#run-map-clip)">
            {features.filter((f) => f.kind === 'fitting' && f.from_mm != null).map((f) => (
              <rect key={f.id} data-testid={`run-map-part-${f.id}`} x={px(f.from_mm!)} y={axisY - 9} width={px(f.to_mm!) - px(f.from_mm!)} height={18} fill="#dee2e6" stroke="#adb5bd">
                <title>{`${f.label}: ${f.from_mm} to ${f.to_mm} mm (${f.file})`}</title></rect>
            ))}
            {cooled && <rect data-testid="run-map-part-cooled_length" x={px(cooled.from_mm!)} y={axisY - 16} width={px(cooled.to_mm!) - px(cooled.from_mm!)} height={32} fill="#d0ebff" stroke="#74c0fc">
              <title>{`${cooled.label}: ${cooled.from_mm} to ${cooled.to_mm} mm, ${cooled.length_mm} mm long (${cooled.file})`}</title></rect>}
            {cap && <line data-testid="run-map-part-capillary" x1={px(cap.from_mm!)} x2={px(cap.to_mm!)} y1={axisY} y2={axisY} stroke="#495057" strokeWidth={3}>
              <title>{`${cap.label}: ${cap.from_mm} to ${cap.to_mm} mm (${cap.file})`}</title></line>}
            {features.filter((f) => f.kind === 'temperature_probe' && f.at_mm != null).map((f) => (
              <g key={f.id} data-testid={`run-map-part-${f.id}`}>
                <path d={`M${px(f.at_mm!)},${axisY + 18} l-6,10 h12 z`} fill="#c92a2a"><title>{`${f.label}: at ${f.at_mm} mm (${f.file})`}</title></path>
                <text x={px(f.at_mm!)} y={axisY + 42} fontSize={10} textAnchor="middle" fill="#c92a2a">block probe</text>
              </g>
            ))}
            {cooled && <text x={(Math.max(px(cooled.from_mm!), L) + Math.min(px(cooled.to_mm!), W - R)) / 2} y={axisY - 34} fontSize={10} textAnchor="middle" fill="#1971c2">cooled length {cooled.length_mm} mm</text>}
            {drawn.map((l) => {
              const cx = px(l.x_mm), sel = picked === l.id, link = !!l.open_link;
              const common = { 'data-testid': `run-map-mark-${l.kind}`, onClick: () => open(l), style: { cursor: 'pointer' }, role: 'button',
                'aria-label': `${l.label}${link ? ': open linked evidence' : ''}`, stroke: sel ? '#000' : link ? '#fff' : 'none', strokeWidth: 2 };
              const tip = <title>{`${l.label} (${KIND[l.kind]}) at ${l.x_mm} mm${l.uncertainty_mm ? ` ±${l.uncertainty_mm}` : ''}${link ? ' · click to open the linked evidence' : ' · no evidence linked'}`}</title>;
              if (l.kind === 'viewing_window') {
                const half = (l.width_mm ?? 0) / 2;
                const x0 = px(l.x_mm - half), x1 = Math.max(px(l.x_mm + half), x0 + 4);
                return <rect key={l.id} {...common} x={x0} y={axisY - 30} width={x1 - x0} height={60} fill={COLOR[l.kind]} fillOpacity={0.25}>{tip}</rect>;
              }
              if (l.kind === 'raman_spot') return <circle key={l.id} {...common} cx={cx} cy={axisY} r={7} fill={COLOR[l.kind]}>{tip}</circle>;
              return <path key={l.id} {...common} d={`M${cx},${axisY - 18} l-7,-12 h14 z`} fill={COLOR[l.kind]}>{tip}</path>;
            })}
            {placed.map((o) => {
              const cx = px(o.x_mm!);
              const tip = <title>{`${o.label} at ${o.x_mm} mm${o.uncertainty_mm ? ` ±${o.uncertainty_mm}` : ''}: ${o.basis}. Click to open the evidence.`}</title>;
              const common = { 'data-testid': `run-map-obs-${o.kind}`, role: 'button', 'aria-label': `${o.label} at ${o.x_mm} mm: open its evidence`, onClick: () => navigate(o.open_link), style: { cursor: 'pointer' } };
              return o.kind === 'spectrum' ? <path key={o.id} {...common} d={`M${cx},${axisY + 8} v10`} stroke={OBS_COLOR[o.kind]} strokeWidth={3}>{tip}</path>
                : <path key={o.id} {...common} d={`M${cx},${axisY - 14} v28`} stroke={OBS_COLOR[o.kind]} strokeWidth={2.5}>{tip}</path>;
            })}
            </g>
            <line x1={L} x2={W - R} y1={128} y2={128} stroke="#adb5bd" />
            {ticks(lo, hi).map((t) => (
              <g key={t}><line x1={px(t)} x2={px(t)} y1={128} y2={132} stroke="#adb5bd" />
                <text x={px(t)} y={144} fontSize={10} textAnchor="middle" fill="#495057">{t}</text></g>
            ))}
            <text x={W - R} y={120} fontSize={10} textAnchor="end" fill="#495057">mm from the {geo.axis_reference} · flow →</text>
          </svg>
        )}
        <Text size="xs" c="dimmed" data-testid="run-map-axis">{rec?.coordinates}</Text>
        {geo?.available && geo.note && <Text size="xs" c="dimmed">{geo.note}</Text>}
        {err && <Alert color="red" variant="light" data-testid="run-map-error">{err}</Alert>}
        {[...drawn, ...listed].map((l) => (
          <Text key={l.id} size="xs" data-testid="run-map-location" fw={picked === l.id ? 700 : undefined}>
            <b>{KIND[l.kind]}</b> {l.label}: {l.x_mm} mm from {l.reference}{l.uncertainty_mm ? ` ±${l.uncertainty_mm}` : ''}{l.width_mm ? ` · ${l.width_mm} mm wide${l.size_basis && l.size_basis !== 'operator-entered' ? ` (from the frame: ${l.size_basis})` : ''}` : ''}{l.kind === 'viewing_window' && l.image_direction ? ` · image runs ${DIRECTION[l.image_direction]}` : ''}{l.channel ? ` · channel ${l.channel}` : ''}{l.spot_um ? ` · spot ${l.spot_um} µm` : ''}
            {geo?.available && !(l.on_axis) ? ' · not drawn: measured from another reference' : ''}
            {l.open_link ? <> · <Link to={l.open_link}>open linked evidence</Link></> : ' · no evidence linked'}
            {' · '}<Anchor component="button" size="xs" onClick={() => correct(l)} data-testid="loc-correct">correct</Anchor>
          </Text>
        ))}
        {placed.length > 0 && (
          <Stack gap={0} data-testid="run-map-observations">
            <Text size="xs" fw={600}>Placed observations</Text>
            {placed.map((o) => <Text key={o.id} size="xs"><span style={{ color: OBS_COLOR[o.kind] }}>▍</span>{o.label}: {o.x_mm} mm{o.uncertainty_mm ? ` ±${o.uncertainty_mm}` : ' (uncertainty not stated)'} · from the {o.basis} · <Link to={o.open_link}>open evidence</Link></Text>)}
          </Stack>
        )}
        {((rec?.unknown?.length ?? 0) > 0 || reasons.length > 0) && (
          <Alert color="gray" variant="light" p="xs" title="Position unknown" data-testid="run-map-unknown">
            {(rec?.unknown ?? []).map((u) => <Text key={u.what + (u.channel ?? '')} size="xs"><b>{u.what}</b>: unknown, {u.reason}</Text>)}
            {reasons.map(({ o, n }) => <Text key={o.id} size="xs"><b>{o.label}{n > 1 ? ` (${n})` : ''}</b>: unknown, {o.reason} · <Link to={o.open_link}>open {n > 1 ? 'the first' : 'evidence'}</Link></Text>)}
          </Alert>
        )}
        <Text size="xs" fw={600} data-testid="loc-title">{correcting ? `Correct “${correcting.label}”: saving adds a new entry and keeps the old one in the record` : 'Add a location'}{correcting && <> · <Anchor component="button" size="xs" onClick={() => { setCorrecting(null); setLabel(''); }}>cancel</Anchor></>}</Text>
        <Group align="end" gap="xs" wrap="wrap">
          <NativeSelect label="Kind" size="xs" w={190} data-testid="loc-kind" value={kind} disabled={!!correcting} onChange={(e) => { setKind(e.currentTarget.value as LocationKind); setEv(''); }} data={Object.entries(KIND).map(([value, l]) => ({ value, label: l }))} />
          <TextInput label="Label" size="xs" data-testid="loc-label" value={label} onChange={(e) => setLabel(e.currentTarget.value)} />
          {geo?.available && <Checkbox size="xs" mb={6} data-testid="loc-on-axis" checked={onAxis} onChange={(e) => setOnAxis(e.currentTarget.checked)} label={`Measured from the ${geo.axis_reference}${kind === 'viewing_window' ? ' to the image centre' : ''}`} />}
          {!useAxis && <TextInput label="Measured from" size="xs" data-testid="loc-ref" value={ref} onChange={(e) => setRef(e.currentTarget.value)} />}
          <NumberInput label="Position (mm)" size="xs" w={110} data-testid="loc-x" value={x} onChange={setX} />
          {kind === 'viewing_window' && <NumberInput label="Width (mm)" placeholder="from frame" size="xs" w={110} value={w} onChange={setW} min={0} data-testid="loc-width" />}
          <NumberInput label="Uncertainty (± mm)" size="xs" w={130} value={unc} onChange={setUnc} min={0} data-testid="loc-unc" />
          {kind === 'viewing_window' && <NativeSelect label="Image, left to right, runs" size="xs" w={170} data-testid="loc-direction" value={dir} onChange={(e) => setDir(e.currentTarget.value)}
            data={[{ value: '', label: 'Not known' }, { value: 'with_flow', label: 'With the flow' }, { value: 'against_flow', label: 'Against the flow' }]} />}
          {kind === 'sensor' && <TextInput label="Channel id" size="xs" w={140} value={chan} onChange={(e) => setChan(e.currentTarget.value)} />}
          <NativeSelect label="Link evidence" size="xs" w={190} data-testid="loc-evidence" value={ev} onChange={(e) => setEv(e.currentTarget.value)}
            data={[{ value: '', label: 'None' }, ...linkable.map((e) => ({ value: e.id, label: e.original_filename ?? e.file }))]} />
          <Button size="xs" data-testid="loc-save" disabled={!label || (!useAxis && !ref) || x === ''} onClick={() => void save()}>{correcting ? 'Save correction' : 'Save location'}</Button>
        </Group>
      </Stack>
    </Card>
  );
}
