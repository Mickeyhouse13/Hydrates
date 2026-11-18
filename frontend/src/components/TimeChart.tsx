/** Real-time time-series chart using uPlot. */
import { useEffect, useRef } from 'react';
import { Box, Text } from '@mantine/core';
import uPlot from 'uplot';
import 'uplot/dist/uPlot.min.css';
import type { TelemetryFrame } from '../types';

export interface Series {
  label: string;
  unit?: string;
  color: string;
  /** key into TelemetryFrame.values */
  channel: string;
}

interface Props {
  frames: TelemetryFrame[];
  series: Series[];
  height?: number;
  title?: string;
  /** Time window in seconds to display */
  window?: number;
}

const KIND_DASH: Record<string, number[]> = {
  simulated: [6, 3],
  estimated: [3, 3],
  inferred: [2, 2],
};

export function TimeChart({ frames, series, height = 260, title, window: win = 300 }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<uPlot | null>(null);

  useEffect(() => {
    if (!containerRef.current) return;
    const el = containerRef.current;

    const opts: uPlot.Options = {
      width: el.clientWidth || 600,
      height,
      title: title ?? undefined,
      cursor: { show: true },
      scales: { x: { time: false } },
      axes: [
        { stroke: '#888', grid: { stroke: '#3333' }, label: 'Elapsed time (s)' },
        { stroke: '#888', grid: { stroke: '#3333' }, size: 60 },
      ],
      series: [
        { label: 'Time' },
        ...series.map((s) => ({
          label: `${s.label}${s.unit ? ` (${s.unit})` : ''}`,
          stroke: s.color,
          width: 1.5,
        })),
      ],
    };

    const u = new uPlot(opts, [new Float64Array(0), ...series.map(() => new Float64Array(0))], el);
    chartRef.current = u;

    const ro = new ResizeObserver(() => {
      if (el.clientWidth > 0) u.setSize({ width: el.clientWidth, height });
    });
    ro.observe(el);

    return () => {
      ro.disconnect();
      u.destroy();
      chartRef.current = null;
    };
  }, [series.length, height, title]);

  // Update data when frames change
  useEffect(() => {
    if (!chartRef.current || frames.length === 0) return;

    const now = frames[frames.length - 1].t_s;
    const cutoff = now - win;

    const visible = frames.filter((f) => f.t_s >= cutoff);
    if (visible.length === 0) return;

    const ts = new Float64Array(visible.map((f) => f.t_s));
    const data: uPlot.AlignedData = [
      ts,
      ...series.map((s) => {
        const vals = new Float64Array(visible.length);
        visible.forEach((f, i) => {
          const sample = f.values[s.channel];
          vals[i] = sample?.value ?? NaN;
        });
        return vals;
      }),
    ];

    // Update dash style based on latest kind per series
    const u = chartRef.current;
    series.forEach((s, idx) => {
      const last = visible[visible.length - 1];
      const sample = last?.values[s.channel];
      const kind = sample?.kind ?? 'simulated';
      const dash = KIND_DASH[kind];
      u.series[idx + 1].dash = dash;
    });

    u.setData(data);
  }, [frames, series, win]);

  return (
    <Box>
      {title && <Text size="sm" fw={600} mb={4}>{title}</Text>}
      <div ref={containerRef} style={{ width: '100%' }} />
    </Box>
  );
}
