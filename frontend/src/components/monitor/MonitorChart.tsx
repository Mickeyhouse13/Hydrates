/** One monitoring chart (uPlot): a single channel against the run's observation time, with a shared time cursor,
 * data-gap shading, saved annotation bands and a drag/click selection. Two of these stacked share the x axis and the cursor. */
import { useEffect, useLayoutEffect, useMemo, useRef } from 'react';
import { Alert, Box, Text } from '@mantine/core';
import uPlot from 'uplot';
import 'uplot/dist/uPlot.min.css';
import type { Basis, Gap, MonPoint } from '../../utils/monitor';
import { safeXRange } from './xRange';

export interface Band { from: number; to: number; id: number }

interface Props {
  testId: string;
  points: MonPoint[];
  channel: 'tC' | 'pBar';
  label: string;
  unit: string;
  color: string;
  basis: Basis;
  xRange: [number, number] | null;
  cursorX: number | null;
  selection: { from: number; to: number } | null;
  gaps: Gap[];
  bands: Band[];
  height?: number;
  syncKey?: string;
  /** a click on the chart (a point) */
  onPick: (x: number) => void;
  /** a drag across the chart (an interval) */
  onSpan: (from: number, to: number) => void;
}

export function MonitorChart(p: Props) {
  const host = useRef<HTMLDivElement>(null);
  const plot = useRef<uPlot | null>(null);
  const live = useRef(p);
  useLayoutEffect(() => { live.current = p; });
  const height = p.height ?? 220;

  const values = useMemo(() => p.points.map((pt) => pt[p.channel]), [p.points, p.channel]);
  const hasData = values.some((v) => v !== null && Number.isFinite(v));

  useEffect(() => {
    const el = host.current;
    if (!el || !hasData) return;
    const draw = (u: uPlot) => {
      const q = live.current;
      const { ctx } = u;
      const { left, top, width, height: h } = u.bbox;
      const band = (a: number, b: number, fill: string) => {
        const x0 = Math.max(left, u.valToPos(a, 'x', true)), x1 = Math.min(left + width, u.valToPos(b, 'x', true));
        if (x1 > x0) { ctx.fillStyle = fill; ctx.fillRect(x0, top, x1 - x0, h); }
      };
      ctx.save();
      q.gaps.forEach((g) => band(g.fromX, g.toX, 'rgba(250,176,5,0.22)'));
      q.bands.forEach((b) => band(b.from, Math.max(b.to, b.from + 1e-6), 'rgba(34,139,230,0.16)'));
      if (q.selection) band(q.selection.from, Math.max(q.selection.to, q.selection.from + 1e-6), 'rgba(132,94,247,0.25)');
      if (q.selection && q.selection.to - q.selection.from < 1e-6) {
        const x = u.valToPos(q.selection.from, 'x', true);
        ctx.strokeStyle = 'rgba(132,94,247,0.9)'; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(x, top); ctx.lineTo(x, top + h); ctx.stroke();
      }
      if (q.cursorX !== null) {
        const x = u.valToPos(q.cursorX, 'x', true);
        if (x >= left && x <= left + width) {
          ctx.strokeStyle = '#212529'; ctx.setLineDash([4, 3]); ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(x, top); ctx.lineTo(x, top + h); ctx.stroke();
        }
      }
      ctx.restore();
    };
    const opts: uPlot.Options = {
      width: el.clientWidth || 600, height,
      cursor: { drag: { x: true, y: false, setScale: false }, sync: p.syncKey ? { key: p.syncKey } : undefined },
      legend: { show: false },
      select: { show: false, left: 0, top: 0, width: 0, height: 0 },
      tzDate: (ts: number) => uPlot.tzDate(new Date(ts * 1000), 'UTC'),            // source timestamps are UTC: never shown in the browser's zone
      scales: { x: { time: p.basis === 'timestamp', range: () => safeXRange(...(live.current.xRange ?? [u0(), u1()])) } },
      axes: [
        { stroke: '#666', grid: { stroke: '#3333' }, label: p.basis === 'timestamp' ? 'Source timestamp (UTC)' : 'Run time (s since start)', size: 44 },
        { stroke: p.color, grid: { stroke: '#3333' }, label: `${p.label} (${p.unit})`, size: 64 },
      ],
      series: [{}, { label: p.label, stroke: p.color, width: 1.6, spanGaps: false, points: { show: false } }],
      hooks: {
        draw: [draw],
        setSelect: [(u) => {
          const s = u.select;
          if (s.width < 4) return;
          const a = u.posToVal(s.left, 'x'), b = u.posToVal(s.left + s.width, 'x');
          u.setSelect({ left: 0, top: 0, width: 0, height: 0 }, false);
          live.current.onSpan(Math.min(a, b), Math.max(a, b));
        }],
        ready: [(u) => {
          let down: number | null = null;
          u.over.addEventListener('mousedown', (e) => { down = e.clientX; });
          u.over.addEventListener('mouseup', (e) => {
            if (down !== null && Math.abs(e.clientX - down) < 4) {
              const r = u.over.getBoundingClientRect();
              live.current.onPick(u.posToVal(e.clientX - r.left, 'x'));
            }
            down = null;
          });
        }],
      },
    };
    const u0 = () => live.current.points[0]?.x ?? 0;
    const u1 = () => live.current.points.at(-1)?.x ?? 1;
    const u = new uPlot(opts, [new Float64Array(0), new Float64Array(0)], el);
    plot.current = u;
    const ro = new ResizeObserver(() => { if (el.clientWidth > 0) u.setSize({ width: el.clientWidth, height }); });
    ro.observe(el);
    return () => { ro.disconnect(); u.destroy(); plot.current = null; };
  }, [hasData, height, p.basis, p.color, p.label, p.unit, p.syncKey]);

  useEffect(() => {
    const u = plot.current;
    if (!u) return;
    const xs = new Float64Array(p.points.map((pt) => pt.x));
    const ys = values.map((v) => (v === null || !Number.isFinite(v) ? null : v));
    u.setData([xs, ys as unknown as number[]], true);
  }, [p.points, values, p.xRange, hasData]);

  useEffect(() => { plot.current?.redraw(false); }, [p.cursorX, p.selection, p.gaps, p.bands]);

  if (!hasData) {
    return (
      <Alert color="gray" variant="light" data-testid={`${p.testId}-empty`}>
        <Text size="sm" fw={600}>{p.label}: no data for this channel</Text>
        <Text size="xs">The run's source did not provide {p.label.toLowerCase()} in the selected period.</Text>
      </Alert>
    );
  }
  return (
    <Box>
      <div ref={host} style={{ width: '100%' }} data-testid={p.testId} data-points={p.points.length} data-gaps={p.gaps.length}
        data-cursor={p.cursorX ?? ''} data-sel-from={p.selection?.from ?? ''} data-sel-to={p.selection?.to ?? ''} data-bands={p.bands.length} />
    </Box>
  );
}
