import { describe, it, expect } from 'vitest';
import { framesInRunWindow, samplesInRunWindow, runWindow, inRunWindowMs } from '../utils/runWindow';
import type { LabRun } from '../types/runControl';
import type { TelemetryFrame } from '../types';
import type { NormalizedSample } from '../types/setup';

const run = (over: Partial<LabRun> = {}, src: Partial<LabRun['source']> = {}) => ({
  run_id: 'r1', started_utc: '2026-01-01T00:00:10Z', ended_utc: null,
  source: { bound_revision: 2, mode: 'SIMULATION', ...src }, ...over,
}) as unknown as LabRun;
const frame = (rev: number | null, wallS: number | null) => ({ config_revision: rev, sampled_wall_unix_s: wallS }) as unknown as TelemetryFrame;
const T0 = Date.parse('2026-01-01T00:00:10Z') / 1000;

describe('run data window', () => {
  it('a run that has not started has no window: nothing is filtered', () => {
    const fs = [frame(1, T0 - 50), frame(2, T0 + 1)];
    expect(runWindow(run({ started_utc: null }))).toBeNull();
    expect(framesInRunWindow(fs, run({ started_utc: null }))).toEqual(fs);
    expect(framesInRunWindow(fs, null)).toEqual(fs);
  });
  it('keeps only bound-revision frames from the start of the run, and stops at its end', () => {
    const fs = [frame(2, T0 - 5), frame(2, T0 + 1), frame(1, T0 + 2), frame(2, T0 + 20), frame(2, null)];
    expect(framesInRunWindow(fs, run())).toEqual([fs[1], fs[3]]);
    const ended = run({ ended_utc: '2026-01-01T00:00:20Z' });
    expect(framesInRunWindow(fs, ended)).toEqual([fs[1]]);
  });
  it('imported-data review sessions are bounded by revision only (original timestamps are not wall time)', () => {
    const r = run({}, { mode: 'CSV_IMPORT' });
    const ss = [{ config_revision: 2, delivered_unix_s: null }, { config_revision: 1, delivered_unix_s: null }] as unknown as NormalizedSample[];
    expect(samplesInRunWindow(ss, r)).toEqual([ss[0]]);
    expect(inRunWindowMs(0, r)).toBe(true);
  });
});
