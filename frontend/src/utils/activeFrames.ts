import type { SourceData } from '../hooks/useSourceData';
import type { Sample, TelemetryFrame } from '../types';

/** Pages that still read raw telemetry frames follow the ACTIVE source: an imported CSV is shown as frames made
 * from its normalized samples (only rail T and upstream P exist, so other channels stay empty); a simulation
 * source keeps only frames stamped with the active revision; with no source nothing from the old stream is shown,
 * except LIVE instrument frames: a LIVE app has no source to select, and its instrument cards need them. */
export function framesForActiveSource(frames: TelemetryFrame[], source: SourceData): TelemetryFrame[] {
  if (!source.active) return source.initialized ? frames.filter((f) => f.mode === 'LIVE') : frames;
  if (source.mode === 'CSV_IMPORT') {
    return source.samples.slice(-600).map((x) => {
      const t = x.elapsed_s ?? 0;
      const mk = (channel: string, value: number) => ({ t_s: t, channel, value, kind: 'measured', quality: 'ok', source: `csv:${source.filename ?? 'import'}` }) as Sample;
      return { t_s: t, mode: 'SIMULATION', experiment_id: null, recording: false,
        source_mode: 'CSV_IMPORT', config_revision: x.config_revision,
        values: { t_rail_c: mk('t_rail_c', x.rail_temperature_c), p_up_bar: mk('p_up_bar', x.upstream_pressure_bar) } } as TelemetryFrame;
    });
  }
  return frames.filter((f) => f.config_revision === source.revision);
}
