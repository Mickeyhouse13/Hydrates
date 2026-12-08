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

import { buildTrajectoryCsv, planRevision, EQUILIBRIUM_SOURCE } from '../utils/ptPlan';

describe('trajectory CSV export', () => {
  const rows = [{ wall: 1, elapsedMin: 1.5, running: true, tC: 5, pBar: 80, spT: 10, spP: 70, stepName: 'Cool, ramp', runId: 'run-42' }];
  const meta = { mode: 'SIMULATION', planName: 'Capillary demo', plan: CAPILLARY_PLAN, tolTK: 0.5, tolPBar: 2, speed: 1 };
  const csv = buildTrajectoryCsv(rows, meta);
  it('carries run id, plan revision, tolerances and equilibrium source in a comment header', () => {
    expect(csv).toContain('# run_id: run-42');
    expect(csv).toContain(`# plan_revision: ${planRevision(CAPILLARY_PLAN)}`);
    expect(csv).toContain('# tolerance_T_K: 0.5');
    expect(csv).toContain('# tolerance_P_bar: 2');
    expect(csv).toContain('# equilibrium_source: Kamath');
    expect(EQUILIBRIUM_SOURCE).toMatch(/indicative/);
  });
  it('has consistent columns and computes deviations', () => {
    const lines = csv.trim().split('\n').filter((l) => !l.startsWith('#'));
    expect(lines[0].split(',').length).toBe(lines[1].split(',').length);
    expect(lines[1]).toContain(',-5.000,10.000,'); // dT = 5-10, dP = 80-70
  });
  it('plan revision changes when a step changes and is stable otherwise', () => {
    const edited = CAPILLARY_PLAN.map((s, i) => (i === 0 ? { ...s, p1Bar: 61 } : s));
    expect(planRevision(CAPILLARY_PLAN)).toBe(planRevision([...CAPILLARY_PLAN]));
    expect(planRevision(edited)).not.toBe(planRevision(CAPILLARY_PLAN));
  });
  it('marks a missing run id', () => {
    expect(buildTrajectoryCsv([{ ...rows[0], runId: null }], meta)).toContain('# run_id: none');
  });
});

describe('saved-run CSV export (does not depend on the page plan or the active source)', () => {
  const rows = [{ wall: 1, elapsedMin: 1.5, running: true, tC: 5, pBar: 80, spT: null, spP: null, stepName: '', runId: 'run-7' }];
  const src = { runId: 'run-7', experimentId: 'e7', mode: 'SIMULATION', revision: 3, filename: null, pressureBasis: 'gauge' };
  it('records the saved run source and leaves subcooling blank unless the basis is absolute', () => {
    const csv = buildTrajectoryCsv(rows, { mode: 'SAVED_RUN', planName: 'none saved with this run', plan: [], tolTK: null, tolPBar: null, speed: null, subcooling: false, source: src });
    expect(csv).toContain('# config_revision: 3');
    expect(csv).toContain('# pressure_basis: gauge');
    expect(csv).toContain('# plan_revision: none');
    expect(csv).toContain('# tolerance_T_K: n/a');
    expect(csv).toContain('# subcooling: blank');
    const data = csv.trim().split('\n').filter((l) => !l.startsWith('#') && !l.startsWith('wall_unix_ms'))[0].split(',');
    expect(data[data.length - 1]).toBe('');
  });
  it('exports the saved custom plan and tolerances', () => {
    const custom = [{ ...CAPILLARY_PLAN[0], name: 'Custom hold', minutes: 12 }];
    const csv = buildTrajectoryCsv(rows, { mode: 'SAVED_RUN', planName: 'custom-x', plan: custom, tolTK: 0.3, tolPBar: 1.5, speed: null, subcooling: true, source: { ...src, pressureBasis: 'absolute' } });
    expect(csv).toContain('# plan_name: custom-x');
    expect(csv).toContain('Custom hold');
    expect(csv).toContain('# tolerance_T_K: 0.3');
    expect(csv).toContain(`# plan_revision: ${planRevision(custom)}`);
  });
});
