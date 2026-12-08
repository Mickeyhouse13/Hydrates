/** Hydrodynamics annotations for the selected saved run: observed flow-regime labels on saved frames (kept apart from the
 *  calculator's model prediction) and saved residence-time estimates (geometry, flow sources, assumptions). Needs a saved run. */
import { useCallback, useEffect, useState } from 'react';
import { Alert, Badge, Button, Card, Group, NumberInput, Select, Stack, Text, TextInput } from '@mantine/core';
import { Link } from 'react-router-dom';
import { portalApi } from '../utils/portalApi';
import { FLOW_REGIMES, type EvidenceObservation, type PortalEvidence, type ResidenceEstimate } from '../types/portal';

const rid = () => (crypto.randomUUID ? crypto.randomUUID() : `r-${Date.now()}-${Math.random()}`);
const pretty = (s: string) => s.replace(/_/g, ' ');

export function FlowRegimePanel({ runKey, modelPrediction }: { runKey: string | null; modelPrediction?: { regime: string; basis: string } | null }) {
  const [frames, setFrames] = useState<PortalEvidence[]>([]);
  const [obs, setObs] = useState<EvidenceObservation[]>([]);
  const [est, setEst] = useState<ResidenceEstimate[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [frameId, setFrameId] = useState<string | null>(null);
  const [regime, setRegime] = useState<string | null>(null);
  const [from, setFrom] = useState<number | string>('');
  const [to, setTo] = useState<number | string>('');
  const [note, setNote] = useState('');
  const [carry, setCarry] = useState(true);
  const [d, setD] = useState<number | string>(500);
  const [len, setLen] = useState<number | string>(1000);
  const [dead, setDead] = useState<number | string>(0);
  const [q, setQ] = useState<number | string>('');
  const [qSrc, setQSrc] = useState<string>('manual');
  const [assume, setAssume] = useState('single-phase plug flow; no dead volume other than that entered');

  const reload = useCallback(() => {
    if (!runKey) return;
    void portalApi.evidence(runKey).then((r) => { if (r.ok) { const imgs = r.data.evidence.filter((e) => e.kind === 'image'); setFrames(imgs); setFrameId((c) => c ?? imgs[0]?.id ?? null); } });
    void portalApi.observations(runKey).then((r) => { if (r.ok) setObs(r.data.observations.filter((o) => o.kind === 'flow_regime')); });
    void portalApi.residenceEstimates(runKey).then((r) => { if (r.ok) setEst(r.data.estimates); });
  }, [runKey]);
  useEffect(() => { reload(); }, [reload]);

  if (!runKey) return <Alert color="gray" variant="light" data-testid="flow-regime-none">Select or open a saved run to label observed flow regimes and save a residence-time estimate. Nothing here is saved without a run.</Alert>;

  const interval = from !== '' && to !== '' ? { t_from_s: Number(from), t_to_s: Number(to) } : {};
  const saveObs = async () => {
    if (!frameId || !regime) return;
    setErr(null);
    const r = await portalApi.addObservation(runKey, { request_id: rid(), evidence_id: frameId, kind: 'flow_regime', regime, note: note || undefined, ...interval,
      ...(carry && modelPrediction ? { model_prediction: modelPrediction } : {}) });
    if (!r.ok) setErr(r.error.error); else { setNote(''); reload(); }
  };
  const saveEst = async () => {
    setErr(null);
    const r = await portalApi.addResidenceEstimate(runKey, { request_id: rid(), inner_diameter_um: Number(d), length_mm: Number(len), dead_volume_ul: Number(dead),
      flow_sources: [{ label: 'entered flow', source: qSrc, q_ul_min: Number(q) }], assumptions: assume.split(/\n|;/).map((s) => s.trim()).filter(Boolean) });
    if (!r.ok) setErr(r.error.error); else reload();
  };

  return (
    <Card withBorder p="sm" data-testid="flow-regime-panel">
      <Stack gap="sm">
        <Group justify="space-between"><Text fw={600} size="sm">Flow-regime observations</Text><Badge variant="light" color="blue">saved with run</Badge></Group>
        {err && <Alert color="red" variant="light" data-testid="flow-regime-error">{err}</Alert>}
        {frames.length === 0 ? <Text size="xs" c="dimmed">This run has no saved frames yet. Import a frame in the Experimental Portal first.</Text> : (
          <Group align="end" gap="xs" wrap="wrap">
            <Select label="Saved frame" size="xs" data-testid="flow-frame" value={frameId} onChange={setFrameId} data={frames.map((f) => ({ value: f.id, label: f.original_filename ?? f.file }))} />
            <Select label="Observed regime" size="xs" data-testid="flow-regime" value={regime} onChange={setRegime} data={FLOW_REGIMES.map((v) => ({ value: v, label: pretty(v) }))} />
            <NumberInput label="From (s, optional)" size="xs" w={110} value={from} onChange={setFrom} min={0} />
            <NumberInput label="To (s)" size="xs" w={90} value={to} onChange={setTo} min={0} />
            <TextInput label="Note" size="xs" value={note} onChange={(e) => setNote(e.currentTarget.value)} />
            <Button size="xs" data-testid="flow-regime-save" disabled={!regime || !frameId} onClick={() => void saveObs()}>Save observation</Button>
          </Group>
        )}
        {modelPrediction && <Text size="xs" c="dimmed">Calculator model result: {modelPrediction.regime} — carried over as a separate, labelled model result{' '}
          <input type="checkbox" checked={carry} onChange={(e) => setCarry(e.currentTarget.checked)} aria-label="Carry model result" /></Text>}
        {obs.map((o) => (
          <Text key={o.id} size="xs" data-testid="flow-regime-saved">
            <b>Observed:</b> {pretty(String(o.data.regime))}{o.data.interval ? ` · ${o.data.interval.t_from_s}–${o.data.interval.t_to_s} s` : ' · single frame'}
            {o.data.model_prediction ? ` · model result: ${o.data.model_prediction.regime}` : ''} · <Link to={o.open_link}>open frame</Link>
          </Text>
        ))}
        <Text fw={600} size="sm" mt="xs">Residence-time estimate</Text>
        <Group align="end" gap="xs" wrap="wrap">
          <NumberInput label="Inner diameter (µm)" size="xs" w={130} value={d} onChange={setD} min={0} />
          <NumberInput label="Length (mm)" size="xs" w={110} value={len} onChange={setLen} min={0} />
          <NumberInput label="Dead volume (µL)" size="xs" w={120} value={dead} onChange={setDead} min={0} />
          <NumberInput label="Flow (µL/min)" size="xs" w={110} data-testid="res-q" value={q} onChange={setQ} min={0} />
          <Select label="Flow source" size="xs" w={150} value={qSrc} onChange={(v) => setQSrc(v ?? 'manual')} data={[{ value: 'manual', label: 'Manual entry' }, { value: 'pump_reported', label: 'Pump-reported' }, { value: 'measured', label: 'Measured' }, { value: 'model', label: 'Model' }]} />
        </Group>
        <TextInput label="Assumptions (separate with ;)" size="xs" value={assume} onChange={(e) => setAssume(e.currentTarget.value)} />
        <Button size="xs" w={200} data-testid="res-save" disabled={!q || !d || !len} onClick={() => void saveEst()}>Save estimate</Button>
        {est.map((e) => e.flow_sources.map((s, i) => (
          <Text key={`${e.id}-${i}`} size="xs" data-testid="res-saved">
            Estimate (model, not measured): {s.residence_time_s.toFixed(1)} s from V = {e.geometry.volume_ul.toFixed(2)} µL at {s.q_ul_min} µL/min ({pretty(s.source)}) · assumptions: {e.assumptions.join('; ')}
          </Text>
        )))}
      </Stack>
    </Card>
  );
}
