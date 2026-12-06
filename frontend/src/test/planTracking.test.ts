import { describe, it, expect } from 'vitest';
import { comparePlan } from '../utils/planTracking';
import type { PlanTracking } from '../types/portal';
import type { MonPoint } from '../utils/monitor';

const tr = (o: Partial<PlanTracking> = {}): PlanTracking => ({ id: 1, run_id: 'r', plan_revision: 'abc', plan_name: 'demo', tol_t: 0.5, tol_p: 2, time_basis: 'elapsed',
  origin_x: 0, origin_kind: 'run_start', source_revision: 1, created_utc: '', stopped_utc: null, active: true,
  plan: [{ id: 'a', name: 'Cool', t0C: 8, t1C: 4, p0Bar: 60, p1Bar: 60, minutes: 1 }, { id: 'b', name: 'Hold', t0C: 4, t1C: 4, p0Bar: 60, p1Bar: 70, minutes: 2 }], ...o });
const pt = (x: number, tC: number | null, pBar: number | null): MonPoint => ({ x, tC, pBar, rev: 1, obsMs: null, recvMs: null, elapsedS: x, kind: 'measured' }) as MonPoint;

describe('comparePlan', () => {
  it('is null when no plan is tracked (a rehearsal alone never produces a comparison)', () => {
    expect(comparePlan(null, [pt(30, 6, 60)], 'elapsed', 'absolute')).toBeNull();
  });
  it('compares the latest run sample with the setpoint at its own time since the plan origin', () => {
    const c = comparePlan(tr(), [pt(10, 7, 60), pt(30, 6.5, 61)], 'elapsed', 'absolute');
    expect(c).toMatchObject({ state: 'ok', stepName: 'Cool', elapsedMin: 0.5, setT: 6, setP: 60 });
    if (c?.state === 'ok') { expect(c.dT).toBeCloseTo(0.5); expect(c.dP).toBeCloseTo(1); }
    const shifted = comparePlan(tr({ origin_x: 10, origin_kind: 'operator_aligned' }), [pt(80, 4, 62)], 'elapsed', 'absolute');
    expect(shifted).toMatchObject({ state: 'ok', stepName: 'Hold' });
  });
  it('says why it is unavailable instead of guessing', () => {
    expect(comparePlan(tr(), [], 'elapsed', 'absolute')).toMatchObject({ state: 'unavailable', reason: expect.stringMatching(/no usable sample/) });
    expect(comparePlan(tr(), [pt(600, 4, 60)], 'elapsed', 'absolute')).toMatchObject({ state: 'unavailable', reason: expect.stringMatching(/outside the plan window/) });
    expect(comparePlan(tr({ origin_x: 100 }), [pt(10, 4, 60)], 'elapsed', 'absolute')).toMatchObject({ state: 'unavailable', reason: expect.stringMatching(/before the plan start/) });
    expect(comparePlan(tr(), [pt(10, 4, 60)], 'timestamp', 'absolute')).toMatchObject({ state: 'unavailable', reason: expect.stringMatching(/time axis/) });
  });
  it('does not compare pressure unless the basis is a known absolute one', () => {
    const c = comparePlan(tr(), [pt(10, 7, 60)], 'elapsed', 'unknown');
    expect(c).toMatchObject({ state: 'ok', dP: null, pressureNote: expect.stringMatching(/not a known absolute basis/) });
  });
});
