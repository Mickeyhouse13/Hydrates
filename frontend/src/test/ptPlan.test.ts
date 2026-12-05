import { describe, it, expect } from 'vitest';
import {
  PAPER_PLAN, CAPILLARY_PLAN, totalMinutes, setpointAt, samplePlan, equilibriumCurve, peqBar,
  equilibriumTempC, subcoolingK, trackStatus,
} from '../utils/ptPlan';

describe('ptPlan', () => {
  it('paper plan totals ~170 h as in the experiment', () => {
    expect(totalMinutes(PAPER_PLAN) / 60).toBeGreaterThan(170);
    expect(totalMinutes(PAPER_PLAN) / 60).toBeLessThan(170.2);
  });
  it('interpolates linearly inside a step and clamps at the ends', () => {
    const s0 = setpointAt(CAPILLARY_PLAN, 0)!;
    expect(s0.pBar).toBeCloseTo(10); expect(s0.stepIndex).toBe(0);
    const mid = setpointAt(CAPILLARY_PLAN, 5)!; // half-way through the 10 min pressurize step
    expect(mid.pBar).toBeCloseTo(35); expect(mid.tC).toBeCloseTo(15);
    const cool = setpointAt(CAPILLARY_PLAN, 20)!; // half-way through the cooling ramp
    expect(cool.stepIndex).toBe(1); expect(cool.tC).toBeCloseTo(8.5);
    const end = setpointAt(CAPILLARY_PLAN, 1e6)!;
    expect(end.finished).toBe(true); expect(end.tC).toBeCloseTo(2);
  });
  it('returns null for an empty plan and samples the full duration', () => {
    expect(setpointAt([], 3)).toBeNull();
    const s = samplePlan(CAPILLARY_PLAN, 60);
    expect(s.min[0]).toBe(0);
    expect(s.min.at(-1)).toBeCloseTo(totalMinutes(CAPILLARY_PLAN));
  });
  it('equilibrium curve rises with temperature and inverts consistently', () => {
    const c = equilibriumCurve(0, 16, 20);
    for (let i = 1; i < c.pBar.length; i++) expect(c.pBar[i]).toBeGreaterThan(c.pBar[i - 1]);
    expect(equilibriumTempC(peqBar(5))).toBeCloseTo(5, 3);
  });
  it('subcooling is positive above the curve and negative below it', () => {
    expect(subcoolingK(2, peqBar(2) * 1.5)).toBeGreaterThan(0);
    expect(subcoolingK(2, peqBar(2) * 0.5)).toBeLessThan(0);
  });
  it('classifies tracking deviation against tolerance', () => {
    expect(trackStatus(0.3, 0.5)).toBe('on-track');
    expect(trackStatus(-0.8, 0.5)).toBe('warning');
    expect(trackStatus(1.5, 0.5)).toBe('out');
    expect(trackStatus(null, 0.5)).toBeNull();
  });
});
