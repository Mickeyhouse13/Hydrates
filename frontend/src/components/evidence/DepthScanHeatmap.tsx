/** A LabSpec depth (or line) scan as one heatmap: scan position (rows) against Raman shift (columns), intensity as colour.
 *  Data: GET /api/raman-peaks/runs/{run}/scans (backend/mh100_app/raman_peaks.py). Intensity is the counts LabSpec saved,
 *  each spectrum put on a common shift grid; nothing is normalised unless the operator asks for it. */
import { useEffect, useMemo, useRef, useState } from 'react';
import { Badge, Card, Group, SegmentedControl, Select, Stack, Switch, Text, Title } from '@mantine/core';
import { useSearchParams } from 'react-router-dom';
import { get } from '../../utils/api';
import { portalApi } from '../../utils/portalApi';
import { fmtTs } from '../portal/format';
import { colourAt, RAMP } from './heatmapColour';

export interface Scan {
  scan_id: string; name: string; format: string; axis: string | null; position_unit: string | null; count: number; complete: boolean;
  positions: (number | null)[]; evidence_ids: string[]; acquired_utc: (string | null)[]; time_per_point: boolean;
  image: string | null; x: number[]; z: number[][]; z_min: number; z_max: number;
  binned?: { native_points: number; columns: number } | null;
}


const BANDS: Record<string, { label: string; lo?: number; hi?: number }> = {
  all: { label: 'Whole range' }, oh: { label: 'O–H 2900–3800', lo: 2900, hi: 3800 },
  co2: { label: 'CO₂ 1250–1420', lo: 1250, hi: 1420 }, ch4: { label: 'CH₄ 2880–2940', lo: 2880, hi: 2940 },
};
const unitText = (u: string | null) => (u === 'um' ? 'µm' : u ?? 'unit not stated');

function Heatmap({ scan, log, normalise, onPick, markRow = null }: { scan: Scan; log: boolean; normalise: boolean; onPick: (row: number) => void; markRow?: number | null }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const [hover, setHover] = useState<{ row: number; col: number } | null>(null);
  const rows = scan.z.length, cols = scan.x.length;
  const values = useMemo(() => {
    const f = (v: number) => (log ? Math.log10(Math.max(1, v - scan.z_min + 1)) : v);
    return scan.z.map((r) => {
      const t = r.map(f);
      if (!normalise) return t;
      const lo = Math.min(...t), hi = Math.max(...t);
      return t.map((v) => (hi > lo ? (v - lo) / (hi - lo) : 0));
    });
  }, [scan, log, normalise]);
  // colour range: 0.5th to 99.5th percentile, so one cosmic-ray spike cannot wash the rest of the scan out
  const [lo, hi, clipped] = useMemo(() => {
    const flat = values.flat().sort((a, b) => a - b);
    const q = (f: number) => flat[Math.min(flat.length - 1, Math.max(0, Math.round(f * (flat.length - 1))))];
    const [a, b] = flat.length > 50 ? [q(0.005), q(0.995)] : [flat[0], flat[flat.length - 1]];
    return [a, b, b < flat[flat.length - 1] || a > flat[0]];
  }, [values]);
  useEffect(() => {
    const c = ref.current;
    const ctx = c?.getContext?.('2d');
    if (!c || !ctx || typeof ctx.createImageData !== 'function') return;     // no real canvas (tests)
    const img = ctx.createImageData(cols, rows);
    values.forEach((r, i) => r.forEach((v, j) => {
      const [R, G, B] = colourAt(hi > lo ? (v - lo) / (hi - lo) : 0);
      const k = 4 * (i * cols + j);
      img.data[k] = R; img.data[k + 1] = G; img.data[k + 2] = B; img.data[k + 3] = 255;
    }));
    ctx.putImageData(img, 0, 0);
  }, [values, lo, hi, rows, cols]);
  const at = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    return { row: Math.min(rows - 1, Math.max(0, Math.floor(((e.clientY - r.top) / r.height) * rows))),
      col: Math.min(cols - 1, Math.max(0, Math.floor(((e.clientX - r.left) / r.width) * cols))) };
  };
  const pos = (i: number) => scan.positions[i];
  return (
    <Stack gap={2}>
      <Group gap={6} wrap="nowrap" align="stretch">
        <Stack justify="space-between" gap={0} w={70} style={{ textAlign: 'right' }}>
          <Text size="xs" c="dimmed">{pos(0) ?? '—'}</Text>
          <Text size="xs" c="dimmed">{scan.axis ?? 'position'} ({unitText(scan.position_unit)})</Text>
          <Text size="xs" c="dimmed">{pos(rows - 1) ?? '—'}</Text>
        </Stack>
        <div style={{ flex: 1, position: 'relative' }}>
          <canvas ref={ref} width={cols} height={rows} data-testid="scan-heatmap" data-rows={rows} data-cols={cols}
            aria-label={`Heatmap of ${rows} spectra: ${scan.axis ?? 'position'} against Raman shift`} role="img"
            style={{ width: '100%', height: Math.max(160, Math.min(420, rows * 14)), imageRendering: 'pixelated', cursor: 'crosshair', display: 'block' }}
            onMouseMove={(e) => setHover(at(e))} onMouseLeave={() => setHover(null)} onClick={(e) => onPick(at(e).row)} />
          {markRow !== null && (
            <div data-testid="scan-onset-marker" data-row={markRow} title="The run's hydrate onset is placed at this spectrum"
              style={{ position: 'absolute', left: 0, right: 0, top: `${((markRow + 0.5) / rows) * 100}%`, borderTop: '2px dashed #f59e0b', pointerEvents: 'none' }}>
              <span style={{ position: 'absolute', right: 4, top: -16, fontSize: 11, background: '#fffbeb', color: '#92400e', padding: '0 4px', borderRadius: 3 }}>hydrate onset</span>
            </div>
          )}
        </div>
      </Group>
      <Group justify="space-between" ml={76}>
        <Text size="xs" c="dimmed">{scan.x[0]?.toFixed(0)}</Text>
        <Text size="xs" c="dimmed">Raman shift (cm⁻¹)</Text>
        <Text size="xs" c="dimmed">{scan.x[cols - 1]?.toFixed(0)}</Text>
      </Group>
      <Group gap={6} ml={76} wrap="nowrap" data-testid="scan-scale">
        <Text size="xs" c="dimmed">{normalise ? '0' : log ? `log ${lo.toFixed(1)}` : lo.toFixed(0)}</Text>
        <div style={{ width: 160, height: 8, borderRadius: 4, background: `linear-gradient(to right, ${RAMP.join(',')})` }} />
        <Text size="xs" c="dimmed">{clipped ? '≥ ' : ''}{normalise ? hi.toFixed(2) : log ? `log ${hi.toFixed(1)} counts` : `${hi.toFixed(0)} counts`}
          {normalise ? ' (each spectrum scaled to its own range)' : ''}{clipped ? ' · colour range 0.5–99.5 % of values, so spikes do not set it' : ''}</Text>
      </Group>
      <Text size="xs" ml={76} data-testid="scan-hover" c={hover ? undefined : 'dimmed'}>
        {hover
          ? `${scan.axis ?? 'position'} ${pos(hover.row)} ${unitText(scan.position_unit)} · ${scan.x[hover.col].toFixed(1)} cm⁻¹ · ${scan.z[hover.row][hover.col].toFixed(0)} counts`
            + (scan.acquired_utc[hover.row] ? ` · ${fmtTs(scan.acquired_utc[hover.row] as string)}` : '') + ' · click to open this spectrum'
          : 'Hover for position, shift and counts; click a row to open that spectrum.'}
      </Text>
      {scan.binned && (
        <Text size="xs" c="dimmed" ml={76} data-testid="scan-binned">
          Each column averages about {Math.round(scan.binned.native_points / scan.binned.columns)} of the spectrum’s {scan.binned.native_points} points
          ({scan.binned.columns} columns); choose a band above to see every point.
        </Text>
      )}
    </Stack>
  );
}

/** onsetEvidenceId: the spectrum the run's onset is placed at; its row is marked when it belongs to the scan shown. */
export function DepthScanHeatmap({ refreshKey = 0, onsetEvidenceId = null }: { refreshKey?: number; onsetEvidenceId?: string | null }) {
  const [sp, setSp] = useSearchParams();
  const runKey = sp.get('run');
  const [band, setBand] = useState('all');
  const [log, setLog] = useState(false);
  const [normalise, setNormalise] = useState(false);
  const [chosen, setChosen] = useState<string | null>(null);
  const [loaded, setLoaded] = useState<{ key: string; scans: Scan[] | null; error: string | null } | null>(null);
  const reqKey = `${runKey}|${band}|${refreshKey}`;

  useEffect(() => {
    if (!runKey) return;
    let alive = true;
    const b = BANDS[band];
    const q = b.lo !== undefined ? `?lo=${b.lo}&hi=${b.hi}` : '';
    get<{ scans: Scan[] }>(`/api/raman-peaks/runs/${encodeURIComponent(runKey)}/scans${q}`)
      .then((d) => { if (alive) setLoaded({ key: reqKey, scans: Array.isArray(d?.scans) ? d.scans : null, error: Array.isArray(d?.scans) ? null : 'unexpected reply' }); })
      .catch((e: Error) => { if (alive) setLoaded({ key: reqKey, scans: null, error: e.message }); });
    return () => { alive = false; };
  }, [runKey, band, reqKey]);

  const current = runKey && loaded?.key === reqKey ? loaded : null;
  const scans = current?.scans ?? [];
  const scan = scans.find((s) => s.scan_id === chosen) ?? scans[scans.length - 1] ?? null;
  if (!runKey || (current && !current.error && scans.length === 0 && band === 'all')) return null;   // nothing to show: no scans in this run

  const open = (row: number) => {
    if (!scan) return;
    const p = new URLSearchParams(sp);
    p.set('item', scan.evidence_ids[row]);
    setSp(p, { replace: true });
  };
  return (
    <Card withBorder p="md" data-testid="depth-scan">
      <Group justify="space-between" mb="xs">
        <Title order={5}>Depth scan</Title>
        {scan && <Badge variant="light" color="gray" data-testid="scan-facts">{scan.count} spectra · {scan.format}</Badge>}
      </Group>
      {current?.error && <Text size="sm" c="red">The scans could not be loaded ({current.error}).</Text>}
      {scans.length === 0 && current && !current.error && <Text size="sm" c="dimmed">No scan covers this band.</Text>}
      {scan && (
        <Stack gap="xs">
          <Group gap="sm">
            {scans.length > 1 && (
              <Select size="xs" w={300} value={scan.scan_id} onChange={(v) => setChosen(v)} data-testid="scan-pick" allowDeselect={false}
                data={scans.map((s) => ({ value: s.scan_id, label: `${s.name} (${s.count})` }))} />
            )}
            <SegmentedControl size="xs" value={band} onChange={setBand} data-testid="scan-band"
              data={Object.entries(BANDS).map(([value, b]) => ({ value, label: b.label }))} />
            <Switch size="xs" label="Log scale" checked={log} onChange={(e) => setLog(e.currentTarget.checked)} />
            <Switch size="xs" label="Scale each spectrum" checked={normalise} onChange={(e) => setNormalise(e.currentTarget.checked)} />
          </Group>
          <Group align="flex-start" wrap="nowrap" gap="md">
            <div style={{ flex: 1, minWidth: 0 }}><Heatmap scan={scan} log={log} normalise={normalise} onPick={open}
              markRow={onsetEvidenceId && scan.evidence_ids.includes(onsetEvidenceId) ? scan.evidence_ids.indexOf(onsetEvidenceId) : null} /></div>
            {scan.image && (
              <Stack gap={2} w={220} data-testid="scan-image">
                <img src={portalApi.evidenceUrl(runKey, scan.image)} alt="Camera image saved by LabSpec with this scan" style={{ width: '100%', borderRadius: 4 }} />
                <Text size="xs" c="dimmed">Camera image LabSpec saved with this scan</Text>
              </Stack>
            )}
          </Group>
          <Text size="xs" c="dimmed" data-testid="scan-timing">
            {scan.time_per_point
              ? `Each point has its own time, from LabSpec's recorded start and scan duration: ${fmtTs(scan.acquired_utc[0] ?? '')} to ${fmtTs(scan.acquired_utc[scan.count - 1] ?? '')}.`
              : scan.format === 'LS6'
                ? 'This LS6 file records no start time or scan duration, so all its points carry the moment the file was written.'
                : 'This scan was saved as TXT, which records no times: all its points carry the moment the file was written. Save as LS6 to get a time per point.'}
            {!scan.complete ? ' Some of this scan’s spectra are missing from the run.' : ''}
          </Text>
        </Stack>
      )}
    </Card>
  );
}
