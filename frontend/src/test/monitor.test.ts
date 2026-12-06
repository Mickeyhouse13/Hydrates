import { describe, it, expect } from 'vitest';
import { buildSearch, deriveAlerts, detectGaps, formatX, monitorLink, nearestIndex, parseParams, pointsFromSamples, pointsFromTelemetry, type MonPoint } from '../utils/monitor';
import type { PlanComparison } from '../utils/planTracking';
import type { NormalizedSample } from '../types/setup';
import type { LabRun } from '../types/runControl';
import type { PortalTelemetry } from '../types/portal';

const T0 = Date.parse('2026-03-02T10:00:00Z') / 1000;
const pt = (x: number, over: Partial<MonPoint> = {}): MonPoint => ({ x, tC: 5, pBar: 50, rev: 3, obsMs: null, recvMs: null, elapsedS: x, kind: null, ...over });
const run = (over: Partial<LabRun['source']> = {}, status = 'running'): LabRun => ({
  run_id: 'abc12345', status, started_utc: '2026-01-01T00:00:00Z', ended_utc: null,
  source: { bound_revision: 3, active_revision: 3, mismatch: false, mode: 'SIMULATION', label: 'Simulation', pressure_basis: 'absolute', ...over },
}) as unknown as LabRun;
const base = { run: run(), points: [pt(0), pt(1)], basis: 'elapsed' as const, transport: 'connected' as const, sourceStatus: 'receiving', plan: null, nowMs: 100000 };
const plan = (over: Record<string, unknown> = {}): PlanComparison => ({ state: 'ok', stepName: 'Step 2', elapsedMin: 3, totalMin: 10, tolT: 0.5, tolP: 2, dT: 1.2, dP: 0.4, setT: 4, setP: 50, atX: 77, pressureNote: null, planRevision: 'r1', ...over }) as PlanComparison;

describe('monitoring URL state', () => {
  it('round-trips the run, window, basis and cursor', () => {
    const q = buildSearch({ run: 'abc12345', basis: 'timestamp', from: T0, to: T0 + 60.1239, at: T0 + 30, follow: false, only: false, note: 7 });
    const p = parseParams(new URLSearchParams(q));
    expect(p).toEqual({ run: 'abc12345', basis: 'timestamp', from: T0, to: T0 + 60.124, at: T0 + 30, follow: false, only: false, note: 7 });
  });
  it('defaults to following the latest data with the run-only switch on, and a window link opens fixed', () => {
    expect(parseParams(new URLSearchParams(''))).toMatchObject({ run: null, follow: true, only: true, from: null, at: null });
    expect(parseParams(new URLSearchParams('from=1&to=2')).follow).toBe(false);
    expect(parseParams(new URLSearchParams('from=1&to=2&follow=1')).follow).toBe(true);
    expect(parseParams(new URLSearchParams('basis=bogus&from=x')).basis).toBeNull();
    expect(monitorLink('/thermal', { run: 'r' })).toBe('/thermal?run=r');
    expect(monitorLink('/', {})).toBe('/');
  });
});

describe('time basis', () => {
  const s = (over: Partial<NormalizedSample>): NormalizedSample => ({ source_mode: 'SIMULATION', config_revision: 3, seq: 0, elapsed_s: 7, source_timestamp_utc: null,
    delivered_unix_s: null, rail_temperature_c: 5, upstream_pressure_bar: 50, pressure_basis: 'absolute', kind: 'simulated', ...over }) as NormalizedSample;
  it('simulated samples are positioned by their own observation time relative to the run start', () => {
    const start = Date.parse('2026-01-01T00:00:00Z') / 1000;
    const r = pointsFromSamples([s({ delivered_unix_s: start + 12.5 }), s({ delivered_unix_s: start - 3 })], run());
    expect(r.basis).toBe('elapsed');
    expect(r.points.map((p) => p.x)).toEqual([12.5, -3]);
    expect(r.points[0].recvMs).toBe((start + 12.5) * 1000);
    expect(r.points[0].elapsedS).toBe(12.5);
  });
  it('imported samples keep the original source timestamps and have no receive time', () => {
    const r = pointsFromSamples([s({ source_mode: 'CSV_IMPORT', source_timestamp_utc: '2026-03-02T10:00:30Z', elapsed_s: 30 })], run({ mode: 'CSV_IMPORT' }));
    expect(r.basis).toBe('timestamp');
    expect(r.points[0]).toMatchObject({ x: T0 + 30, obsMs: (T0 + 30) * 1000, recvMs: null, elapsedS: 30 });
  });
  it('elapsed-only imports use the file\'s own elapsed offset', () => {
    const r = pointsFromSamples([s({ source_mode: 'CSV_IMPORT', elapsed_s: 60 })], null);
    expect(r).toMatchObject({ basis: 'elapsed', points: [{ x: 60, obsMs: null }] });
  });
  it('saved telemetry maps the same way and drops samples without a time', () => {
    const t = { source_mode: 'CSV_IMPORT', bound_revision: 4, time_basis: { kind: 'source_timestamp', label: '' }, window: undefined,
      samples: [{ t_s: 0, t_run_s: null, source_timestamp_utc: '2026-03-02T10:00:00Z', rail_temperature_c: 1, upstream_pressure_bar: 2, kind: 'imported' },
        { t_s: 1, t_run_s: null, source_timestamp_utc: null, rail_temperature_c: 1, upstream_pressure_bar: 2, kind: 'imported' }] } as unknown as PortalTelemetry;
    const r = pointsFromTelemetry(t);
    expect(r.basis).toBe('timestamp');
    expect(r.points).toHaveLength(1);
    expect(r.points[0]).toMatchObject({ x: T0, rev: 4, recvMs: null });
  });
  it('formats timestamps in UTC and elapsed time in readable units', () => {
    expect(formatX(T0, 'timestamp')).toBe('2026-03-02T10:00:00Z');
    expect(formatX(12.34, 'elapsed')).toBe('12.3 s');
    expect(formatX(300, 'elapsed')).toBe('5.0 min');
    expect(formatX(7200, 'elapsed')).toBe('2.00 h');
  });
});

describe('gaps and cursor lookup', () => {
  const series = (xs: number[]) => xs.map((x) => pt(x));
  it('finds an interval with no samples and nothing in an evenly spaced series', () => {
    expect(detectGaps(series([0, 30, 60, 90, 120]))).toEqual([]);
    expect(detectGaps(series([0, 30, 60, 240, 270, 300]))).toEqual([{ fromX: 60, toX: 240, seconds: 180 }]);
    expect(detectGaps(series([0, 30, 600]))).toEqual([]);                      // too few samples to know the cadence
  });
  it('picks the nearest sample for a cursor position', () => {
    const p = series([0, 10, 20, 30]);
    expect(nearestIndex(p, 12)).toBe(1);
    expect(nearestIndex(p, 16)).toBe(2);
    expect(nearestIndex(p, -50)).toBe(0);
    expect(nearestIndex(p, 500)).toBe(3);
    expect(nearestIndex([], 1)).toBe(-1);
  });
});

describe('overview alerts', () => {
  it('is quiet when the run, source and data are consistent', () => {
    expect(deriveAlerts(base)).toEqual([]);
  });
  it('flags a source mismatch, linking to the run\'s chart', () => {
    const a = deriveAlerts({ ...base, run: run({ mismatch: true, active_revision: 5 }) });
    expect(a.map((x) => x.id)).toContain('mismatch');
    expect(a[0].to).toMatch(/^\/thermal\?run=abc12345&basis=elapsed/);
  });
  it('reports a started run with no eligible samples', () => {
    const a = deriveAlerts({ ...base, points: [] });
    expect(a.find((x) => x.id === 'no-samples')?.detail).toMatch(/revision 3/);
  });
  it('keeps transport and freshness apart', () => {
    expect(deriveAlerts({ ...base, transport: 'disconnected' }).find((x) => x.id === 'transport')?.level).toBe('error');
    expect(deriveAlerts({ ...base, sourceStatus: 'waiting' }).find((x) => x.id === 'stale')?.level).toBe('warning');
    expect(deriveAlerts({ ...base, sourceStatus: 'waiting' }).some((x) => x.id === 'transport')).toBe(false);
    expect(deriveAlerts({ ...base, transport: 'disconnected', run: run({}, 'ended') })).toEqual([]);            // an ended run is not live
  });
  it('links a data gap to a window around it with the run and time basis', () => {
    const points = [0, 30, 60, 240, 270, 300].map((x) => pt(x));
    const a = deriveAlerts({ ...base, points });
    const g = a.find((x) => x.id.startsWith('gap'))!;
    expect(g.detail).toMatch(/180 s/);
    expect(g.to).toBe('/thermal?run=abc12345&basis=elapsed&from=-120&to=420');
  });
  it('labels a tolerance deviation as a comparison with the plan, and never alerts without tracked, usable data', () => {
    const a = deriveAlerts({ ...base, plan: plan() }).find((x) => x.id === 'plan')!;
    expect(a.title).toMatch(/plan tolerance/i);
    expect(a.detail).toMatch(/from the plan/);
    expect(a.detail).toMatch(/not a safety limit/);
    expect(a.to).toBe('/pt-trajectory?run=abc12345&basis=elapsed&at=77');
    expect(deriveAlerts({ ...base, plan: plan({ dT: 0.2, dP: 1 }) }).some((x) => x.id === 'plan')).toBe(false);          // within tolerance
    expect(deriveAlerts({ ...base, plan: { state: 'unavailable', reason: 'x', planRevision: 'r1' } }).some((x) => x.id === 'plan')).toBe(false);   // unavailable never alerts
    expect(deriveAlerts({ ...base, plan: null }).some((x) => x.id === 'plan')).toBe(false);                                   // no tracking, no plan alert
  });
});
