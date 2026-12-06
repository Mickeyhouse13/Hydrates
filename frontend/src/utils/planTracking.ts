/** Comparison of a run's own samples with the plan the operator explicitly tracks for it. The same function backs
 * Overview and P-T Trajectory, so both pages show the same numbers for the same run. Read-only: never an instrument command. */
import type { PlanTracking } from '../types/portal';
import type { Basis, MonPoint } from './monitor';
import { setpointAt, totalMinutes, type PlanStep } from './ptPlan';

export type PlanComparison =
  | { state: 'ok'; stepName: string; elapsedMin: number; totalMin: number; tolT: number; tolP: number; dT: number | null; dP: number | null;
      setT: number; setP: number; atX: number; pressureNote: string | null; planRevision: string }
  | { state: 'unavailable'; reason: string; planRevision: string };

const asStep = (s: PlanTracking['plan'][number]): PlanStep => ({ ...s, note: s.note ?? '' });

/** `pressureBasis`: only an absolute upstream pressure can be compared with the plan's absolute bar setpoints. */
export function comparePlan(tr: PlanTracking | null, points: MonPoint[], basis: Basis, pressureBasis: string | null): PlanComparison | null {
  if (!tr) return null;
  const bad = (reason: string): PlanComparison => ({ state: 'unavailable', reason: `Plan comparison unavailable: ${reason}`, planRevision: tr.plan_revision });
  const want = tr.time_basis === 'source_timestamp' ? 'timestamp' : 'elapsed';
  if (basis !== want) return bad(`the plan origin is on the ${want} time axis but the chart uses ${basis}.`);
  const last = [...points].reverse().find((p) => p.tC !== null || p.pBar !== null);
  if (!last) return bad('this run has no usable sample yet.');
  const elapsedMin = (last.x - tr.origin_x) / 60;
  const plan = tr.plan.map(asStep);
  const total = totalMinutes(plan);
  if (elapsedMin < -0.01) return bad(`the latest sample is ${(-elapsedMin).toFixed(1)} min before the plan start.`);
  if (elapsedMin > total + 0.01) return bad(`the latest sample is outside the plan window (${total.toFixed(1)} min from the plan start).`);
  const sp = setpointAt(plan, elapsedMin);
  if (!sp) return bad('the plan has no steps.');
  const absolute = pressureBasis === 'absolute';
  return { state: 'ok', stepName: plan[sp.stepIndex].name, elapsedMin, totalMin: total, tolT: tr.tol_t, tolP: tr.tol_p,
    dT: last.tC !== null ? last.tC - sp.tC : null, dP: absolute && last.pBar !== null ? last.pBar - sp.pBar : null,
    setT: sp.tC, setP: sp.pBar, atX: last.x,
    pressureNote: absolute ? null : `Pressure is not compared: the run's pressure basis is ${pressureBasis ?? 'unknown'}, not a known absolute basis.`,
    planRevision: tr.plan_revision };
}
