/** Raman peak tracking for the selected run: one measured band quantity per spectrum, plotted against time or temperature.
 *  Measurements come from backend/mh100_app/raman_peaks.py (baseline-subtracted band positions, heights, areas, ratios).
 *  Nothing here identifies a phase by itself: the plot shows the measured trend, with the reference positions beside it. */
import { useEffect, useMemo, useState } from 'react';
import { Alert, Anchor, Badge, Card, Group, SegmentedControl, Stack, Table, Text, Title } from '@mantine/core';
import { useSearchParams } from 'react-router-dom';
import { get } from '../../utils/api';
import { portalApi } from '../../utils/portalApi';
import { fmt, METRICS, type MetricKey, type Peaks } from './peakMetrics';

interface Row {
  evidence_id: string; acquired_utc: string | null; t_run_s: number | null; temperature_c: number | null; temperature_dt_s: number | null;
  scan: { position: number | null; index: number | null; count: number | null; position_unit?: string | null; axis?: string | null } | null;
  peaks: Peaks; time_per_point?: boolean; image?: string | null;
}
interface Tracking {
  run_id: string | null; rows: Row[]; snr_found: number;
  temperature: { label: string | null; available: boolean; reason: string | null; match_window_s: number };
}

const W = 900, H = 220, L = 60, R = 16, T = 10, B = 34;

/** pts: [x, y, own time?]. A point without a time of its own (a TXT scan's points all carry the file's write time) is drawn hollow. */
function Plot({ pts, xLabel, yLabel, testId }: { pts: [number, number, boolean?][]; xLabel: string; yLabel: string; testId: string }) {
  if (pts.length === 0) return null;
  const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
  let [x0, x1] = [Math.min(...xs), Math.max(...xs)], [y0, y1] = [Math.min(...ys), Math.max(...ys)];
  if (x1 === x0) { x0 -= 1; x1 += 1; }
  if (y1 === y0) { y0 -= Math.abs(y0) * 0.05 || 1; y1 += Math.abs(y1) * 0.05 || 1; }
  const pad = (y1 - y0) * 0.08; y0 -= pad; y1 += pad;
  const sx = (v: number) => L + ((v - x0) / (x1 - x0)) * (W - L - R);
  const sy = (v: number) => T + ((y1 - v) / (y1 - y0)) * (H - T - B);
  const digits = y1 - y0 < 1 ? 3 : y1 - y0 < 20 ? 1 : 0;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label={`${yLabel} against ${xLabel}`} data-testid={testId} data-points={pts.length}>
      {[0, 0.5, 1].map((f) => { const v = y1 - f * (y1 - y0); return (
        <g key={f}><line x1={L} x2={W - R} y1={sy(v)} y2={sy(v)} stroke="#e2e8f0" />
          <text x={L - 6} y={sy(v) + 4} textAnchor="end" fontSize={11} fill="#64748b">{v.toFixed(digits)}</text></g>); })}
      {[0, 0.5, 1].map((f) => { const v = x0 + f * (x1 - x0); return (
        <text key={f} x={sx(v)} y={H - 16} textAnchor={f === 0 ? 'start' : f === 1 ? 'end' : 'middle'} fontSize={11} fill="#64748b">{v.toFixed(1)}</text>); })}
      <text x={(L + W - R) / 2} y={H - 2} textAnchor="middle" fontSize={11} fill="#475569">{xLabel}</text>
      <path d={pts.map((p, i) => `${i ? 'L' : 'M'}${sx(p[0]).toFixed(1)},${sy(p[1]).toFixed(1)}`).join(' ')} fill="none" stroke="#94a3b8" strokeWidth={1} />
      {pts.map((p, i) => <circle key={i} cx={sx(p[0])} cy={sy(p[1])} r={4} fill={p[2] === false ? '#ffffff' : '#2563eb'} stroke="#2563eb" strokeWidth={2}
        data-own-time={p[2] === false ? 'no' : 'yes'} />)}
    </svg>
  );
}

/** refreshKey: bump to re-read (a new spectrum was saved to the run). */
export function RamanPeakTracking({ refreshKey = 0 }: { refreshKey?: number }) {
  const [sp] = useSearchParams();
  const runKey = sp.get('run');
  // what was loaded, for which run: a result for another run is never shown
  const [loaded, setLoaded] = useState<{ key: string; data: Tracking | null; error: string | null } | null>(null);
  const [metric, setMetric] = useState<MetricKey>('oh');
  const [axis, setAxis] = useState<'time' | 'temperature' | 'position'>('time');

  useEffect(() => {
    if (!runKey) return;
    let alive = true;
    get<Tracking>(`/api/raman-peaks/runs/${encodeURIComponent(runKey)}`)
      .then((d) => {
        if (!alive) return;
        if (d && Array.isArray(d.rows) && d.temperature) setLoaded({ key: runKey, data: d, error: null });
        else setLoaded({ key: runKey, data: null, error: 'unexpected reply from the app server' });
      })
      .catch((e: Error) => { if (alive) setLoaded({ key: runKey, data: null, error: e.message }); });
    return () => { alive = false; };
  }, [runKey, refreshKey]);
  const current = runKey && loaded?.key === runKey ? loaded : null;
  const data = current?.data ?? null;
  const error = current?.error ?? null;

  const available = useMemo(() => (Object.keys(METRICS) as MetricKey[]).filter((k) => data?.rows.some((r) => METRICS[k].get(r.peaks) !== null)), [data]);
  const shown: MetricKey = available.includes(metric) ? metric : available[0] ?? metric;
  const m = METRICS[shown];
  const pts = useMemo(() => (data?.rows ?? []).flatMap((r): [number, number, boolean][] => {
    const v = m.get(r.peaks);
    const x = axis === 'time' ? (r.t_run_s === null ? null : r.t_run_s / 60) : axis === 'position' ? r.scan?.position ?? null : r.temperature_c;
    // only a scan point without a time of its own is marked: a single spectrum's file time is its time
    return v === null || x === null ? [] : [[x, v, !(r.scan && r.time_per_point === false)]];
  }), [data, m, axis]);
  const sharedTime = (data?.rows ?? []).some((r) => r.scan && r.time_per_point === false);
  const posRow = data?.rows.find((r) => r.scan?.position != null);
  const posLabel = posRow ? `${posRow.scan?.axis ?? 'scan position'} (${posRow.scan?.position_unit === 'um' ? 'µm' : posRow.scan?.position_unit ?? 'unit not stated in a TXT export'})` : 'scan position';
  const temps = useMemo(() => (data?.rows ?? []).flatMap((r): [number, number][] =>
    r.t_run_s !== null && r.temperature_c !== null ? [[r.t_run_s / 60, r.temperature_c]] : []), [data]);

  return (
    <Card withBorder p="md" data-testid="peak-tracking">
      <Group justify="space-between" mb="xs">
        <Title order={5}>Peak tracking</Title>
        {data && <Badge variant="light" color="gray" data-testid="peak-tracking-count">{data.rows.length} spectra</Badge>}
      </Group>
      {!runKey && <Text size="sm" c="dimmed" data-testid="peak-tracking-no-run">Choose a run in the saved spectra panel to track its bands over time.</Text>}
      {error && <Alert color="red" variant="light">Peak tracking could not be loaded ({error}).</Alert>}
      {data && data.rows.length === 0 && <Text size="sm" c="dimmed" data-testid="peak-tracking-empty">This run has no Raman spectra yet.</Text>}
      {data && data.rows.length > 0 && (
        <Stack gap="xs">
          {available.length === 0
            ? <Text size="sm" c="dimmed" data-testid="peak-tracking-none">No band was found clearly enough (signal-to-noise ≥ {data.snr_found}) in this run's spectra.</Text>
            : (
              <>
                <Group gap="sm">
                  <SegmentedControl size="xs" value={shown} onChange={(v) => setMetric(v as MetricKey)} data-testid="peak-metric"
                    data={available.map((k) => ({ value: k, label: METRICS[k].label }))} />
                  <SegmentedControl size="xs" value={axis} onChange={(v) => setAxis(v as 'time' | 'temperature' | 'position')} data-testid="peak-axis"
                    data={[{ value: 'time', label: 'vs time' }, { value: 'temperature', label: 'vs temperature', disabled: !data.temperature.available },
                      { value: 'position', label: 'vs scan position', disabled: !data.rows.some((r) => r.scan?.position != null) }]} />
                </Group>
                <Plot pts={pts} testId="peak-plot" yLabel={`${m.label}${m.unit ? ` (${m.unit})` : ''}`}
                  xLabel={axis === 'time' ? 'minutes since run start' : axis === 'position' ? posLabel
                    : `${data.temperature.label ?? 'temperature'} (°C)`} />
                {axis !== 'position' && sharedTime && (
                  <Text size="xs" c="dimmed" data-testid="peak-shared-time">
                    Hollow points: spectra of a scan saved as TXT, which records no times, so they all carry the moment the file was written.
                    Save as LS6 to give each point its own time, or use “vs scan position”.
                  </Text>
                )}
                <Text size="xs" c="dimmed" data-testid="peak-note">{m.note}</Text>
              </>
            )}
          {axis === 'time' && temps.length > 1 && (
            <>
              <Text size="xs" fw={600}>{data.temperature.label} at each spectrum (°C)</Text>
              <Plot pts={temps} testId="peak-temperature" xLabel="minutes since run start" yLabel="temperature (°C)" />
            </>
          )}
          {!data.temperature.available && (
            <Text size="xs" c="dimmed" data-testid="peak-no-temperature">No temperature to match: {data.temperature.reason}</Text>
          )}
          <details>
            <summary><Text span size="xs">Every spectrum ({data.rows.length})</Text></summary>
            <Table fz="xs" striped mt={4} data-testid="peak-table">
              <Table.Thead><Table.Tr>
                <Table.Th>min</Table.Th><Table.Th>°C</Table.Th><Table.Th>scan</Table.Th><Table.Th>O–H ratio</Table.Th>
                <Table.Th>CO₂ lower / upper</Table.Th><Table.Th>split</Table.Th><Table.Th>CH₄</Table.Th><Table.Th>image</Table.Th>
              </Table.Tr></Table.Thead>
              <Table.Tbody>
                {data.rows.slice(0, 500).map((r) => (
                  <Table.Tr key={r.evidence_id}>
                    <Table.Td>{r.t_run_s === null ? '—' : fmt(r.t_run_s / 60, 1)}</Table.Td>
                    <Table.Td>{fmt(r.temperature_c, 2)}</Table.Td>
                    <Table.Td>{r.scan ? `${r.scan.index}/${r.scan.count} @ ${fmt(r.scan.position, 1)}` : '—'}</Table.Td>
                    <Table.Td>{fmt(METRICS.oh.get(r.peaks), 3)}</Table.Td>
                    <Table.Td>{r.peaks.co2?.found ? `${fmt(r.peaks.co2.lower?.position_cm1, 1)} / ${fmt(r.peaks.co2.upper?.position_cm1, 1)}` : '—'}</Table.Td>
                    <Table.Td>{fmt(METRICS.co2split.get(r.peaks), 1)}</Table.Td>
                    <Table.Td>{r.peaks.ch4?.band?.found ? `${fmt(r.peaks.ch4.band.position_cm1, 1)}${r.peaks.ch4.classification ? ` (${r.peaks.ch4.classification})` : ''}` : '—'}</Table.Td>
                    <Table.Td>{r.image && runKey ? <Anchor size="xs" href={portalApi.evidenceUrl(runKey, r.image)} target="_blank">camera</Anchor> : '—'}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </details>
        </Stack>
      )}
    </Card>
  );
}

/** One line for the live LabSpec spectrum. */
export function PeakSummary({ peaks }: { peaks: Peaks | undefined }) {
  if (!peaks) return null;
  const parts: string[] = [];
  const oh = METRICS.oh.get(peaks);
  if (oh !== null) parts.push(`O–H ratio ${fmt(oh, 2)}`);
  if (peaks.co2?.found) parts.push(`CO₂ ${fmt(peaks.co2.lower?.position_cm1, 1)} / ${fmt(peaks.co2.upper?.position_cm1, 1)} cm⁻¹ (split ${fmt(peaks.co2.split_cm1, 1)})`);
  if (peaks.ch4?.band?.found) parts.push(`CH₄ ${fmt(peaks.ch4.band.position_cm1, 1)} cm⁻¹${peaks.ch4.classification ? ` (${peaks.ch4.classification})` : ''}`);
  return (
    <Text size="xs" data-testid="labspec-peaks">
      {parts.length ? parts.join(' · ') : 'No O–H, CO₂ or CH₄ band found clearly in this spectrum.'}
    </Text>
  );
}
