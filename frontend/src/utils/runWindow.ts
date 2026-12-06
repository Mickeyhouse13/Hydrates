/** The data window of a lab run: samples of ITS bound source revision, inside the time the run was open.
 * Imported-data review sessions have no wall-clock window (their samples keep the original timestamps), so only the
 * revision applies there. A run that has not started has no window yet. */
import type { TelemetryFrame } from '../types';
import type { LabRun } from '../types/runControl';
import type { NormalizedSample } from '../types/setup';

export interface RunWindow { revision: number; fromMs: number | null; toMs: number | null }

export function runWindow(run: LabRun | null | undefined): RunWindow | null {
  if (!run || !run.started_utc) return null;
  const review = run.source.mode === 'CSV_IMPORT';
  return {
    revision: run.source.bound_revision,
    fromMs: review ? null : Date.parse(run.started_utc),
    toMs: review || !run.ended_utc ? null : Date.parse(run.ended_utc),
  };
}

const inTime = (ms: number | null, w: RunWindow) =>
  (w.fromMs === null || (ms !== null && ms >= w.fromMs)) && (w.toMs === null || (ms !== null && ms <= w.toMs));

export function framesInRunWindow(frames: TelemetryFrame[], run: LabRun | null | undefined): TelemetryFrame[] {
  const w = runWindow(run);
  if (!w) return frames;
  return frames.filter((f) => f.config_revision === w.revision
    && inTime(f.sampled_wall_unix_s != null ? f.sampled_wall_unix_s * 1000 : null, w));
}

export function samplesInRunWindow(samples: NormalizedSample[], run: LabRun | null | undefined): NormalizedSample[] {
  const w = runWindow(run);
  if (!w) return samples;
  return samples.filter((s) => s.config_revision === w.revision
    && inTime(s.delivered_unix_s != null ? s.delivered_unix_s * 1000 : null, w));
}

export function inRunWindowMs(ms: number, run: LabRun | null | undefined): boolean {
  const w = runWindow(run);
  return !w || inTime(ms, w);
}
