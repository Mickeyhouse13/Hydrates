import { useEffect, useState } from 'react';
import { Alert, Badge, Button, Card, Group, Loader, Modal, SimpleGrid, Stack, Text } from '@mantine/core';
import { IconPhoto, IconWaveSine } from '@tabler/icons-react';
import { portalApi } from '../../utils/portalApi';
import type { PortalEvidence } from '../../types/portal';
import { fmtTs } from './format';
import { parseSpectrum } from './logic';

export function SpectrumPlot({ points }: { points: { x: number; y: number }[] }) {
  if (points.length < 2) return <Text size="sm" c="dimmed">The spectrum file has too few points to plot.</Text>;
  const xs = points.map((p) => p.x), ys = points.map((p) => p.y);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const W = 560, H = 220, pad = 36;
  const sx = (x: number) => pad + ((x - x0) / (x1 - x0 || 1)) * (W - pad - 8);
  const sy = (y: number) => H - pad - ((y - y0) / (y1 - y0 || 1)) * (H - pad - 8);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="Raman spectrum" data-testid="spectrum-plot">
      <polyline fill="none" stroke="#7048e8" strokeWidth="1.5" points={points.map((p) => `${sx(p.x)},${sy(p.y)}`).join(' ')} />
      <line x1={pad} y1={H - pad} x2={W - 8} y2={H - pad} stroke="#888" /><line x1={pad} y1={8} x2={pad} y2={H - pad} stroke="#888" />
      <text x={W / 2} y={H - 6} fontSize="11" textAnchor="middle" fill="#666">Wavenumber (cm⁻¹): {x0} – {x1}</text>
      <text x={4} y={14} fontSize="11" fill="#666">Intensity: {y0} – {y1}</text>
    </svg>
  );
}

function When({ e }: { e: PortalEvidence }) {
  return (
    <Stack gap={0}>
      <Text size="xs" data-testid="evidence-acquired">Acquired: {e.acquired_utc ? `${fmtTs(e.acquired_utc)}${e.acquisition_timestamp_source ? ` (${e.acquisition_timestamp_source.replace(/_/g, ' ')})` : ''}` : 'no acquisition timestamp recorded'}</Text>
      <Text size="xs" c="dimmed" data-testid="evidence-captured">Saved to this record: {e.captured_utc ? fmtTs(e.captured_utc) : 'time not recorded'}{e.t_s !== null ? ` · t = ${e.t_s.toFixed(1)} s` : ''}</Text>
    </Stack>
  );
}

export function EvidenceTab({ recKey }: { recKey: string }) {
  const [items, setItems] = useState<PortalEvidence[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [open, setOpen] = useState<PortalEvidence | null>(null);
  const [spectrum, setSpectrum] = useState<{ x: number; y: number }[] | 'loading' | 'error' | null>(null);

  useEffect(() => {
    let alive = true;
    portalApi.evidence(recKey).then((r) => { if (!alive) return; if (r.ok) setItems(r.data.evidence); else setErr(r.error.error); });
    return () => { alive = false; };
  }, [recKey]);

  const openItem = async (e: PortalEvidence) => {
    setOpen(e);
    if (e.kind === 'raman') {
      setSpectrum('loading');
      try {
        const r = await fetch(portalApi.evidenceUrl(recKey, e.file));
        if (!r.ok) throw new Error(String(r.status));
        setSpectrum(parseSpectrum(await r.text()));
      } catch { setSpectrum('error'); }
    } else setSpectrum(null);
  };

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
              {e.provenance === 'missing' && <Text size="xs" c="orange" data-testid="evidence-provenance-missing">Provenance unavailable: {e.provenance_note}</Text>}
              <Group gap="xs">
                <Button size="compact-xs" variant="light" onClick={() => void openItem(e)}>Open</Button>
                <Button size="compact-xs" variant="subtle" component="a" href={portalApi.evidenceUrl(recKey, e.file)} download>Download file</Button>
                <Text size="xs" c="dimmed">{e.file}</Text>
              </Group>
            </Stack>
          </Card>
        ))}
      </SimpleGrid>
      <Modal opened={open !== null} onClose={() => setOpen(null)} size="lg" title={open ? `${open.kind === 'image' ? 'Microscope image' : 'Raman spectrum'} — ${open.file}` : ''}>
        {open && (
          <Stack gap="sm" data-testid="evidence-viewer">
            {open.kind === 'image' ? (
              <img src={portalApi.evidenceUrl(recKey, open.file)} alt={`Microscope image ${open.file}`} style={{ width: '100%', borderRadius: 4 }} />
            ) : spectrum === 'loading' ? <Loader size="sm" /> : spectrum === 'error' || spectrum === null ? (
              <Alert color="yellow" variant="light">The spectrum file could not be read.</Alert>
            ) : <SpectrumPlot points={spectrum} />}
            <When e={open} />
            {open.kind === 'image' && open.pixel_scale_calibrated === false && <Text size="xs" c="orange">Pixel scale is not calibrated for this image.</Text>}
          </Stack>
        )}
      </Modal>
    </Stack>
  );
}
