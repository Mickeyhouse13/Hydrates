/** Temperature + upstream pressure for ONE stored record. Static data; two y axes so each keeps its own unit. */
import { useEffect, useRef } from 'react';
import { Box } from '@mantine/core';
import uPlot from 'uplot';
import 'uplot/dist/uPlot.min.css';
import type { PortalTelemetry } from '../../types/portal';
import { xOf } from './logic';

export function PortalChart({ telemetry, height = 300 }: { telemetry: PortalTelemetry; height?: number }) {
  const ref = useRef<HTMLDivElement>(null);
  const kind = telemetry.time_basis.kind;

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const pts = telemetry.samples
      .map((s) => ({ x: xOf(s, kind), t: s.rail_temperature_c, p: s.upstream_pressure_bar }))
      .filter((r): r is { x: number; t: number | null; p: number | null } => r.x !== null);
    const isTime = kind === 'source_timestamp';
    const opts: uPlot.Options = {
      width: el.clientWidth || 640, height,
      tzDate: isTime ? (ts) => uPlot.tzDate(new Date(ts * 1000), 'Etc/UTC') : undefined,
      scales: { x: { time: isTime }, T: { auto: true }, P: { auto: true } },
      axes: [
        { stroke: '#888', grid: { stroke: '#3333' }, label: isTime ? 'Source timestamp (UTC)' : 'Elapsed time since run start (s)' },
        { scale: 'T', stroke: '#c92a2a', label: `Rail temperature (${telemetry.units.rail_temperature})`, size: 60, grid: { stroke: '#3333' } },
        { scale: 'P', side: 1, stroke: '#1971c2', label: `Upstream pressure (${telemetry.units.upstream_pressure}, ${telemetry.pressure_basis})`, size: 70, grid: { show: false } },
      ],
      series: [
        { label: isTime ? 'Timestamp' : 'Elapsed' },
        { label: `Rail T (${telemetry.units.rail_temperature})`, scale: 'T', stroke: '#c92a2a', width: 1.5, points: { show: pts.length < 200 } },
        { label: `Upstream P (${telemetry.units.upstream_pressure})`, scale: 'P', stroke: '#1971c2', width: 1.5, points: { show: pts.length < 200 } },
      ],
    };
    const data: uPlot.AlignedData = [
      Float64Array.from(pts.map((r) => r.x)),
      pts.map((r) => r.t) as unknown as number[],
      pts.map((r) => r.p) as unknown as number[],
    ];
    const u = new uPlot(opts, data, el);
    const ro = new ResizeObserver(() => { if (el.clientWidth > 0) u.setSize({ width: el.clientWidth, height }); });
    ro.observe(el);
    return () => { ro.disconnect(); u.destroy(); };
  }, [telemetry, kind, height]);

  return <Box ref={ref} data-testid="portal-chart" role="img" aria-label="Rail temperature and upstream pressure of the selected run" style={{ width: '100%' }} />;
}
