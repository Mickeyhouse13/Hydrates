/** Reactor Map for a saved run: the exact stage revision the run used, and where the viewing window, Raman spot and sensors were,
 *  each linked to saved evidence. Positions are operator-entered (not surveyed), each against a stated reference point. */
import { useCallback, useEffect, useState } from 'react';
import { Alert, Badge, Button, Card, Group, NumberInput, Select, Stack, Text, TextInput } from '@mantine/core';
import { Link } from 'react-router-dom';
import { portalApi } from '../utils/portalApi';
import type { LocationKind, PortalEvidence, ReactorMapRecord } from '../types/portal';

const rid = () => (crypto.randomUUID ? crypto.randomUUID() : `r-${Date.now()}-${Math.random()}`);
const KIND: Record<LocationKind, string> = { viewing_window: 'Viewing window', raman_spot: 'Raman spot', sensor: 'Sensor' };
const COLOR: Record<LocationKind, string> = { viewing_window: '#1c7ed6', raman_spot: '#e8590c', sensor: '#2b8a3e' };

export function RunStageMap({ runKey }: { runKey: string | null }) {
  const [rec, setRec] = useState<ReactorMapRecord | null>(null);
  const [evidence, setEvidence] = useState<PortalEvidence[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [kind, setKind] = useState<LocationKind>('viewing_window');
  const [label, setLabel] = useState('');
  const [ref, setRef] = useState('');
  const [x, setX] = useState<number | string>('');
  const [w, setW] = useState<number | string>('');
  const [chan, setChan] = useState('');
  const [ev, setEv] = useState<string | null>(null);

  const reload = useCallback(() => {
    if (!runKey) return;
    void portalApi.reactorMap(runKey).then((r) => { if (r.ok) setRec(r.data); });
    void portalApi.evidence(runKey).then((r) => { if (r.ok) setEvidence(r.data.evidence); });
  }, [runKey]);
  useEffect(() => { reload(); }, [reload]);

  if (!runKey) return <Alert color="gray" variant="light" data-testid="run-map-none">Open a saved run to record its stage layout. Locations are saved with the run, not on this page.</Alert>;
  const shown = (rec?.locations ?? []).filter((l) => !l.superseded);
  const xs = shown.map((l) => l.x_mm);
  const lo = Math.min(0, ...xs), hi = Math.max(1, ...xs);
  const px = (v: number) => 20 + ((v - lo) / (hi - lo || 1)) * 560;

  const save = async () => {
    setErr(null);
    const body: Record<string, unknown> = { request_id: rid(), kind, label, reference: ref, x_mm: x === '' ? null : Number(x), evidence_id: ev ?? undefined };
    if (kind === 'viewing_window' && w !== '') body.width_mm = Number(w);
    if (kind === 'sensor') body.channel = chan;
    const r = await portalApi.addLocation(runKey, body);
    if (!r.ok) setErr(r.error.error); else { setLabel(''); reload(); }
  };

  return (
    <Card withBorder p="sm" data-testid="run-map">
      <Stack gap="sm">
        <Group justify="space-between"><Text fw={600} size="sm">Stage layout for this run</Text><Badge variant="light" color="blue">saved with run</Badge></Group>
        {rec?.stage_revision
          ? <Text size="xs" data-testid="run-map-revision">Stage revision {rec.stage_revision.label} · {rec.stage_revision.id} · {rec.stage_revision.n_files} files · {rec.stage_revision.status} (identifies the files used; does not certify the physical stage)</Text>
          : <Text size="xs" c="dimmed" data-testid="run-map-revision">This run did not use a stage configuration, so no stage revision is recorded.</Text>}
        <svg viewBox="0 0 600 70" width="100%" role="img" aria-label="Positions along the stage" data-testid="run-map-svg">
          <line x1="20" y1="35" x2="580" y2="35" stroke="#868e96" strokeWidth="2" />
          {shown.map((l) => <circle key={l.id} data-testid={`run-map-mark-${l.kind}`} cx={px(l.x_mm)} cy={35} r={6} fill={COLOR[l.kind]}><title>{`${l.label} (${KIND[l.kind]}) ${l.x_mm} mm`}</title></circle>)}
        </svg>
        <Text size="xs" c="dimmed">{rec?.coordinates}</Text>
        {err && <Alert color="red" variant="light" data-testid="run-map-error">{err}</Alert>}
        {shown.map((l) => (
          <Text key={l.id} size="xs" data-testid="run-map-location">
            <b>{KIND[l.kind]}</b> {l.label}: {l.x_mm} mm from {l.reference}{l.uncertainty_mm ? ` ±${l.uncertainty_mm}` : ''}{l.channel ? ` · channel ${l.channel}` : ''}{l.spot_um ? ` · spot ${l.spot_um} µm` : ''}
            {l.open_link ? <> · <Link to={l.open_link}>open linked evidence</Link></> : ' · no evidence linked'}
          </Text>
        ))}
        <Group align="end" gap="xs" wrap="wrap">
          <Select label="Kind" size="xs" w={140} value={kind} onChange={(v) => setKind((v as LocationKind) ?? 'viewing_window')} data={Object.entries(KIND).map(([value, l]) => ({ value, label: l }))} />
          <TextInput label="Label" size="xs" data-testid="loc-label" value={label} onChange={(e) => setLabel(e.currentTarget.value)} />
          <TextInput label="Measured from" size="xs" data-testid="loc-ref" value={ref} onChange={(e) => setRef(e.currentTarget.value)} />
          <NumberInput label="Position (mm)" size="xs" w={110} data-testid="loc-x" value={x} onChange={setX} />
          {kind === 'viewing_window' && <NumberInput label="Width (mm)" size="xs" w={100} value={w} onChange={setW} min={0} />}
          {kind === 'sensor' && <TextInput label="Channel id" size="xs" w={140} value={chan} onChange={(e) => setChan(e.currentTarget.value)} />}
          <Select label="Link evidence" size="xs" w={190} clearable value={ev} onChange={setEv} data={evidence.map((e) => ({ value: e.id, label: e.original_filename ?? e.file }))} />
          <Button size="xs" data-testid="loc-save" disabled={!label || !ref || x === ''} onClick={() => void save()}>Save location</Button>
        </Group>
      </Stack>
    </Card>
  );
}
