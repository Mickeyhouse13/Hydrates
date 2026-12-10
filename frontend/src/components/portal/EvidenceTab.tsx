import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Alert, Anchor, Badge, Button, Card, Group, Loader, Modal, SimpleGrid, Stack, Text } from '@mantine/core';
import { IconPhoto, IconWaveSine } from '@tabler/icons-react';
import { portalApi } from '../../utils/portalApi';
import type { PortalEvidence } from '../../types/portal';
import { fmtTs } from './format';
import { useSpectrumFile } from '../../hooks/useRunEvidence';
import { FrameViewer } from '../evidence/FrameViewer';
import { SpectrumView } from '../evidence/SpectrumView';
import { separation, verifiedScale } from '../../utils/evidenceMarks';

function When({ e }: { e: PortalEvidence }) {
  return (
    <Stack gap={0}>
      <Text size="xs" data-testid="evidence-acquired">Acquired: {e.acquired_utc ? `${fmtTs(e.acquired_utc)}${e.arrival_time_only ? ' (arrival time only: when the file appeared, not when LabSpec acquired it)' : e.acquisition_timestamp_source ? ` (${e.acquisition_timestamp_source.replace(/_/g, ' ')})` : ''}` : 'no acquisition timestamp recorded'}</Text>
      <Text size="xs" c="dimmed" data-testid="evidence-captured">Saved to this record: {e.captured_utc ? fmtTs(e.captured_utc) : 'time not recorded'}{e.t_s !== null ? ` · t = ${e.t_s.toFixed(1)} s` : ''}</Text>
    </Stack>
  );
}

function Details({ e }: { e: PortalEvidence }) {
  const cal = verifiedScale(e.calibration);
  return (
    <Stack gap={2} data-testid="evidence-details">
      {e.origin === 'import' && <Text size="xs" data-testid="evidence-import-info">Imported by {e.imported_by ?? 'an unidentified user'} · original file {e.original_filename ?? e.original_file} · sha256 {e.sha256?.slice(0, 12)}…</Text>}
      <Text size="xs" data-testid="evidence-alignment">{e.alignment
        ? `Time alignment: operator offset ${e.alignment.offset_s} s on the run's ${e.alignment.time_basis === 'elapsed' ? 'elapsed-time' : 'timestamp'} axis${e.alignment.original_timestamp_utc ? `; original timestamp ${fmtTs(e.alignment.original_timestamp_utc)}` : ''}`
        : 'Time alignment: unknown — reviewable here, not linked to a chart interval'}</Text>
      {e.kind === 'image' && <Text size="xs" data-testid="evidence-calibration">{cal ? `Calibration: ${cal.um_per_px} ± ${cal.um_per_px_sigma} µm/px — ${cal.reference}` : 'No verified pixel scale: pixel coordinates only.'}</Text>}
      {e.sample_location && <Text size="xs">Sample location: {e.sample_location}</Text>}
      {e.instrument_metadata && <Text size="xs" c="dimmed">Instrument metadata: {Object.entries(e.instrument_metadata).map(([k, v]) => `${k} = ${v}`).join('; ')}</Text>}
      {e.processing.length > 0 && <Text size="xs" data-testid="evidence-processing">Processing saved: {e.processing.map((p) => `${p.method} (${p.created_utc ? fmtTs(p.created_utc) : ''})`).join('; ')}</Text>}
    </Stack>
  );
}

function ObservationList({ e }: { e: PortalEvidence }) {
  if (e.observations.length === 0) return null;
  const sep = e.kind === 'image' ? separation(e.observations, e.calibration) : null;
  return (
    <Stack gap={2} data-testid="evidence-observations">
      <Text size="xs" fw={600}>Observations</Text>
      {e.observations.map((o) => (
        <Text key={o.id} size="xs" data-testid="evidence-observation">
          {o.kind === 'flow_regime' ? `Observed flow regime: ${String(o.data.regime).replace(/_/g, ' ')}${o.data.interval ? ` (${o.data.interval.t_from_s}–${o.data.interval.t_to_s} s)` : ' (this frame)'}${o.data.model_prediction ? ` — calculator model result: ${o.data.model_prediction.regime}` : ''}${o.note ? ` — ${o.note}` : ''}`
            : o.kind === 'peak' ? `Peak ${(o.data.position_cm1 as number).toFixed(1)} cm⁻¹ — ${o.status}${o.assignment ? `: ${o.assignment}` : ''}`
          : `${o.kind === 'candidate_onset' ? 'Candidate onset' : 'Front position'}: x ${o.data.x_px} px, y ${o.data.y_px} px`}{o.actor ? ` — ${o.actor}` : ''}
        </Text>
      ))}
      {sep && <Text size="xs">Onset to front: {sep.px.toFixed(1)} px{sep.physical ? ` = ${sep.physical.um.toFixed(1)} µm` : ''}</Text>}
    </Stack>
  );
}

function Viewer({ recKey, e }: { recKey: string; e: PortalEvidence }) {
  const raw = useSpectrumFile(recKey, e.kind === 'raman' ? e.file : null);
  const [params] = useSearchParams();
  const highlight = Number(params.get('obs')) || null;
  return (
    <Stack gap="sm" data-testid="evidence-viewer">
      {e.kind === 'image' ? (
        e.dimensions ? <FrameViewer src={portalApi.evidenceUrl(recKey, e.file)} alt={`Microscope image ${e.file}`} width={e.dimensions.width_px} height={e.dimensions.height_px}
          calibration={e.calibration} observations={e.observations} highlightId={highlight} />
          : <img src={portalApi.evidenceUrl(recKey, e.file)} alt={`Microscope image ${e.file}`} style={{ width: '100%', borderRadius: 4 }} />
      ) : raw.loading ? <Loader size="sm" /> : !raw.data ? (
        <Alert color="yellow" variant="light">The spectrum file could not be read.</Alert>
      ) : <div data-testid="spectrum-plot"><SpectrumView raw={{ x: raw.data.x, y: raw.data.y }} view="raw" markers={e.observations} showReference={false} /></div>}
      <When e={e} />
      <Details e={e} />
      <ObservationList e={e} />
      {e.kind === 'image' && e.pixel_scale_calibrated === false && !e.calibration && <Text size="xs" c="orange">Pixel scale is not calibrated for this image.</Text>}
      <Group gap="sm">
        {e.chart_link && <Anchor component={Link} to={e.chart_link} size="xs" data-testid="evidence-chart-link">Open chart interval</Anchor>}
        <Anchor component={Link} to={`/raman-microscope?${new URLSearchParams({ section: e.kind === 'image' ? 'microscope' : 'raman', run: recKey, item: e.id })}`} size="xs" data-testid="evidence-open-review">{e.kind === 'image' ? 'Review and mark in Raman & Microscope' : 'Review in Raman & Microscope'}</Anchor>
        {e.original_file && <Anchor size="xs" href={portalApi.evidenceUrl(recKey, e.original_file)} download>Download original</Anchor>}
      </Group>
    </Stack>
  );
}

export function EvidenceTab({ recKey }: { recKey: string }) {
  const [items, setItems] = useState<PortalEvidence[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [params, setParams] = useSearchParams();
  const openId = params.get('item');
  const open = items?.find((i) => i.id === openId) ?? null;
  const setOpen = (id: string | null) => { const p = new URLSearchParams(params); if (id) p.set('item', id); else { p.delete('item'); p.delete('obs'); } setParams(p, { replace: true }); };

  useEffect(() => {
    let alive = true;
    portalApi.evidence(recKey).then((r) => { if (!alive) return; if (r.ok) setItems(r.data.evidence); else setErr(r.error.error); });
    return () => { alive = false; };
  }, [recKey]);

  if (err) return <Alert color="red" variant="light">{err}</Alert>;
  if (!items) return <Group gap="xs"><Loader size="xs" /><Text size="sm" c="dimmed">Loading evidence…</Text></Group>;
  if (items.length === 0) {
    return <Alert color="gray" variant="light" title="No evidence saved" data-testid="evidence-empty">No microscope images or Raman spectra are saved with this record. Use Flag missing evidence in Log &amp; Notes if some should exist.</Alert>;
  }
  return (
    <Stack gap="sm" data-testid="evidence-tab">
      <Text size="xs" c="dimmed">Stored files only. Opening evidence never contacts an instrument and works with no connection.</Text>
      <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }}>
        {items.map((e) => (
          <Card key={e.id} withBorder p="sm" data-testid={`evidence-${e.kind}`}>
            <Stack gap={6}>
              <Group gap="xs" justify="space-between">
                <Group gap={6}>{e.kind === 'image' ? <IconPhoto size={16} /> : <IconWaveSine size={16} />}<Text size="sm" fw={600}>{e.kind === 'image' ? 'Microscope image' : 'Raman spectrum'}</Text></Group>
                <Badge size="xs" color={e.synchronization === 'hardware_synchronized' ? 'green' : 'gray'} variant="light" data-testid="evidence-sync">
                  {e.synchronization === 'hardware_synchronized' ? 'Hardware-synchronized' : 'Not hardware-synchronized'}
                </Badge>
              </Group>
              {e.kind === 'image' && (
                <img src={portalApi.evidenceUrl(recKey, e.file)} alt={`Microscope image ${e.file}`} loading="lazy" data-testid="evidence-thumb"
                  style={{ width: '100%', maxHeight: 160, objectFit: 'contain', background: '#111', borderRadius: 4 }} />
              )}
              <When e={e} />
              <Text size="xs" data-testid="evidence-source">Source: {e.source ?? 'not recorded'}{e.data_kind ? ` · ${e.data_kind}` : ''}{e.mode ? ` · ${e.mode}` : ''}</Text>
              <Text size="xs" data-testid="evidence-request">{e.requested_by === 'operator' ? 'Operator-requested' : e.requested_by ? `Requested by: ${e.requested_by.replace(/_/g, ' ')}` : 'Request origin not recorded'}{e.clock_basis ? ` · clock: ${e.clock_basis.replace(/_/g, ' ')}` : ''}</Text>
              {e.origin === 'import' && <Group gap={6}><Badge size="xs" variant="outline" color="indigo" data-testid="evidence-imported">Imported{e.imported_utc ? ` ${fmtTs(e.imported_utc)}` : ''}</Badge>
                <Badge size="xs" variant="light" color={e.alignment ? 'green' : 'gray'} data-testid="evidence-aligned">{e.alignment ? 'Time aligned' : 'Alignment unknown'}</Badge>
                {e.observations.length > 0 && <Badge size="xs" variant="light" color="grape" data-testid="evidence-obs-count">{e.observations.length} observation{e.observations.length === 1 ? '' : 's'}</Badge>}</Group>}
              {e.provenance === 'missing' && <Text size="xs" c="orange" data-testid="evidence-provenance-missing">Provenance unavailable: {e.provenance_note}</Text>}
              <Group gap="xs">
                <Button size="compact-xs" variant="light" onClick={() => setOpen(e.id)}>Open</Button>
                <Button size="compact-xs" variant="subtle" component="a" href={portalApi.evidenceUrl(recKey, e.file)} download>Download file</Button>
                <Text size="xs" c="dimmed">{e.file}</Text>
              </Group>
            </Stack>
          </Card>
        ))}
      </SimpleGrid>
      <Modal opened={open !== null} onClose={() => setOpen(null)} size="lg" title={open ? `${open.kind === 'image' ? 'Microscope image' : 'Raman spectrum'} — ${open.file}` : ''}>
        {open && <Viewer recKey={recKey} e={open} />}
      </Modal>
    </Stack>
  );
}
