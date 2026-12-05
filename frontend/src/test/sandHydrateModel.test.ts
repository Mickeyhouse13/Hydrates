import { describe, it, expect } from 'vitest';
import {
  PAPER_STEP_F1, simulateLumped, simulateMap, equilibriumPressurePa, equilibriumTemperatureK,
  zFactorCH4, bathTemperatureK, type LumpedInput,
} from '../utils/sandHydrateModel';

const base = (mode: 'kinetic' | 'equilibrium'): LumpedInput => ({
  mode, kin: PAPER_STEP_F1, p0_pa: 9.5e6, t0_k: 288.2, sA0: 0.42, sH0: 1e-3, ua_w_k: 3, duration_h: 6,
});

describe('sand hydrate model', () => {
  it('equilibrium curve is self-consistent and near 2.8-3.0 MPa at 275 K', () => {
    const p = equilibriumPressurePa(275);
    expect(p / 1e6).toBeGreaterThan(2.5);
    expect(p / 1e6).toBeLessThan(3.2);
    expect(equilibriumTemperatureK(p)).toBeCloseTo(275, 3);
  });
  it('methane Z is ~0.8 at 9.5 MPa, 288 K and ~1 at low pressure', () => {
    expect(zFactorCH4(9.5e6, 288)).toBeGreaterThan(0.72);
    expect(zFactorCH4(9.5e6, 288)).toBeLessThan(0.88);
    expect(zFactorCH4(1e5, 300)).toBeGreaterThan(0.99);
  });
  it('bath ramps from ~288 K to 274.5 K and holds', () => {
    expect(bathTemperatureK(0)).toBeCloseTo(287.7, 1);
    expect(bathTemperatureK(5)).toBe(274.5);
  });
  it('conserves methane and stays above equilibrium pressure', () => {
    const r = simulateLumped(base('kinetic'));
    expect(r.ch4_balance_error).toBeLessThan(1e-9);
    r.p_mpa.forEach((p, i) => { if (r.t_h[i] > 1) expect(p).toBeGreaterThanOrEqual(equilibriumPressurePa(r.t_k[i]) / 1e6 - 0.05); });
  });
  it('equilibrium reaction depletes pressure faster than kinetic reaction', () => {
    const k = simulateLumped(base('kinetic'));
    const e = simulateLumped(base('equilibrium'));
    const at1h = (r: typeof k) => r.p_mpa[r.t_h.findIndex((t) => t >= 1)];
    expect(at1h(e)).toBeLessThan(at1h(k));
  });
  it('2-D map gives heterogeneous hydrate with more near the cooled wall', () => {
    const m = simulateMap({
      kin: PAPER_STEP_F1, p0_pa: 9.5e6, t0_k: 288.2, sA_top: 0.3, sA_bottom: 0.6, sH0: 1e-3,
      k_eff: 2.5, duration_h: 6, snapshots: 6,
    });
    const s = m.snaps[m.snaps.length - 1];
    const mid = Math.floor(m.nz / 2) * m.nr;
    expect(s.sH[mid + m.nr - 1]).toBeGreaterThan(s.sH[mid]);
  });
});
