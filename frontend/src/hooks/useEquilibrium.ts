/** The hydrate equilibrium curve of the run's own guest gas. Methane keeps the page's local Kamath fit; every other gas comes from the
 * server's model for that gas, and a gas without a curve gets none. One gas's curve is never drawn for another. */
import { useEffect, useMemo, useState } from 'react';
import { portalApi } from '../utils/portalApi';
import { equilibriumCurve, equilibriumTempC, EQUILIBRIUM_SOURCE } from '../utils/ptPlan';
import type { EquilibriumCurve } from '../types/ptStages';

export interface Equilibrium { label: string; source: string; tC: number[]; pBar: number[]; /** null outside the curve's range */ teq: (pBar: number) => number | null }

const METHANE = /^(ch4|methane)$/i;

export function interpTeq(c: Pick<EquilibriumCurve, 't_c' | 'p_bar'>, p: number): number | null {
  const n = c.p_bar.length;
  if (n < 2 || !(p >= c.p_bar[0] && p <= c.p_bar[n - 1])) return null;
  const i = Math.min(Math.max(c.p_bar.findIndex((x) => x >= p), 1), n - 1);
  const [p0, p1, t0, t1] = [c.p_bar[i - 1], c.p_bar[i], c.t_c[i - 1], c.t_c[i]];
  return t0 + ((p - p0) / (p1 - p0)) * (t1 - t0);
}

export function useEquilibrium(gas: string): Equilibrium | null {
  const methane = METHANE.test(gas.trim());
  const [got, setGot] = useState<{ gas: string; curve: EquilibriumCurve | null } | null>(null);
  useEffect(() => {
    if (methane || !gas) return;
    let alive = true;
    void portalApi.equilibrium(gas).then((r) => { if (alive) setGot({ gas, curve: r.ok && Array.isArray(r.data?.t_c) ? r.data : null }); });
    return () => { alive = false; };
  }, [gas, methane]);
  return useMemo(() => {
    if (methane) return { label: 'CH4 equilibrium (Kamath fit, indicative)', source: EQUILIBRIUM_SOURCE, ...equilibriumCurve(0, 18), teq: equilibriumTempC };
    const c = got?.gas === gas ? got.curve : null;
    return c && { label: `${c.gas} equilibrium (model)`, source: c.model.reference, tC: c.t_c, pBar: c.p_bar, teq: (p: number) => interpTeq(c, p) };
  }, [methane, gas, got]);
}
