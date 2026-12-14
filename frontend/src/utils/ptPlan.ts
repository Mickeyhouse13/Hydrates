/** Planned pressure-temperature trajectory ("recipe") for a hydrate-formation run, plus the maths
 * to read the setpoint at any elapsed time and to compare it with measured values.
 * Units on this page: temperature in °C, pressure in bar (absolute), time in minutes.
 * PLANNING / MONITORING ONLY: nothing here is ever sent to a TEC, pump or back-pressure regulator. */
import { equilibriumPressurePa } from './sandHydrateModel';

export interface PlanStep {
  id: string;
  name: string;
  /** what the step does, shown in the table */
  note: string;
  t0C: number;
  t1C: number;
  p0Bar: number;
  p1Bar: number;
  minutes: number;
}

const K = 273.15;
const mpa = (x: number) => x * 10; // MPa -> bar
const c = (k: number) => +(k - K).toFixed(2);

/** The 7-step excess-water experiment of Yin et al. (2018), Tables 2 and 3 / Fig. 4–5.
 * Step F1 cools the bath from 288.2 K to 274.5 K; durations: 220 s, 2 h, 24 h, 250 s, 72 h, 44 s, 72 h. */
export const PAPER_PLAN: PlanStep[] = [
  { id: 'I1', name: 'I1 · 1st water injection', note: '50 mL/min for 220 s', t0C: c(288.2), t1C: c(288.2), p0Bar: mpa(6.3), p1Bar: mpa(9.6), minutes: 220 / 60 },
  { id: 'S1', name: 'S1 · Stabilization', note: 'phase redistribution', t0C: c(288.2), t1C: c(288.2), p0Bar: mpa(9.6), p1Bar: mpa(9.5), minutes: 120 },
  { id: 'F1', name: 'F1 · Cooling, 1st formation', note: 'bath 288.2 → 274.5 K', t0C: c(288.2), t1C: c(274.5), p0Bar: mpa(9.5), p1Bar: mpa(3.2), minutes: 24 * 60 },
  { id: 'I2', name: 'I2 · 2nd water injection', note: '50 mL/min for 250 s', t0C: c(274.5), t1C: c(274.5), p0Bar: mpa(3.2), p1Bar: mpa(9.5), minutes: 250 / 60 },
  { id: 'F2', name: 'F2 · 2nd formation', note: 'hold at 274.5 K', t0C: c(274.5), t1C: c(274.5), p0Bar: mpa(9.5), p1Bar: mpa(6.5), minutes: 72 * 60 },
  { id: 'I3', name: 'I3 · 3rd water injection', note: '30 mL/min for 44 s', t0C: c(274.5), t1C: c(274.5), p0Bar: mpa(6.5), p1Bar: mpa(9.5), minutes: 44 / 60 },
  { id: 'F3', name: 'F3 · 3rd formation', note: 'hold at 274.5 K', t0C: c(274.5), t1C: c(274.5), p0Bar: mpa(9.5), p1Bar: mpa(8.7), minutes: 72 * 60 },
];

/** A short, editable starting point for a capillary-reactor run (illustrative values, not qualified limits). */
export const CAPILLARY_PLAN: PlanStep[] = [
  { id: 'A', name: 'Pressurize', note: 'raise CH4 pressure at warm rail', t0C: 15, t1C: 15, p0Bar: 10, p1Bar: 60, minutes: 10 },
  { id: 'B', name: 'Cool to subcooling', note: 'ramp rail temperature', t0C: 15, t1C: 2, p0Bar: 60, p1Bar: 60, minutes: 20 },
  { id: 'C', name: 'Hold and observe', note: 'hydrate formation window', t0C: 2, t1C: 2, p0Bar: 60, p1Bar: 60, minutes: 30 },
];

export function totalMinutes(plan: PlanStep[]): number {
  return plan.reduce((s, x) => s + Math.max(x.minutes, 0), 0);
}

export interface Setpoint {
  tC: number;
  pBar: number;
  stepIndex: number;
  /** 0..1 progress within the current step */
  stepProgress: number;
  finished: boolean;
}

/** Linear interpolation within the step that contains `elapsedMin`. */
export function setpointAt(plan: PlanStep[], elapsedMin: number): Setpoint | null {
  if (plan.length === 0) return null;
  let t = Math.max(elapsedMin, 0);
  for (let i = 0; i < plan.length; i++) {
    const s = plan[i];
    const d = Math.max(s.minutes, 1e-9);
    if (t <= d || i === plan.length - 1) {
      const f = Math.min(t / d, 1);
      return {
        tC: s.t0C + (s.t1C - s.t0C) * f,
        pBar: s.p0Bar + (s.p1Bar - s.p0Bar) * f,
        stepIndex: i,
        stepProgress: f,
        finished: i === plan.length - 1 && t >= d,
      };
    }
    t -= d;
  }
  return null;
}

/** Sampled plan for time-series charts: minutes, temperature, pressure. */
export function samplePlan(plan: PlanStep[], points = 240): { min: number[]; tC: number[]; pBar: number[] } {
  const total = totalMinutes(plan);
  const min: number[] = [], tC: number[] = [], pBar: number[] = [];
  for (let i = 0; i <= points; i++) {
    const m = (total * i) / points;
    const sp = setpointAt(plan, m);
    if (!sp) break;
    min.push(m); tC.push(sp.tC); pBar.push(sp.pBar);
  }
  return { min, tC, pBar };
}

/** Methane-hydrate equilibrium curve (Kamath fit, indicative), in °C and bar. */
export function equilibriumCurve(tMinC = 0, tMaxC = 16, n = 60): { tC: number[]; pBar: number[] } {
  const tC: number[] = [], pBar: number[] = [];
  for (let i = 0; i <= n; i++) {
    const t = tMinC + ((tMaxC - tMinC) * i) / n;
    tC.push(t);
    pBar.push(equilibriumPressurePa(t + K) / 1e5);
  }
  return { tC, pBar };
}

/** Equilibrium pressure (bar) at a temperature in °C, and subcooling = T_eq(P) − T (K). */
export const peqBar = (tC: number) => equilibriumPressurePa(tC + K) / 1e5;
export function equilibriumTempC(pBar: number): number {
  return 8533.8 / (38.98 - Math.log(pBar * 100)) - K; // P in kPa inside the fit
}
export const subcoolingK = (tC: number, pBar: number) => equilibriumTempC(pBar) - tC;

export type TrackStatus = 'on-track' | 'warning' | 'out';
/** Classify a deviation against a tolerance (warning at 100 %, out at 200 % of tolerance). */
export function trackStatus(dev: number | null, tol: number): TrackStatus | null {
  if (dev === null || !Number.isFinite(dev)) return null;
  const a = Math.abs(dev);
  return a <= tol ? 'on-track' : a <= 2 * tol ? 'warning' : 'out';
}

/** Provenance of the equilibrium curve drawn and used for subcooling on the P-T page. */
export const EQUILIBRIUM_SOURCE = 'Kamath 1984 correlation ln(P/kPa)=38.98-8533.8/T, indicative, ~273-286 K';

/** Deterministic short fingerprint of the plan steps (FNV-1a) so an exported CSV identifies the exact plan used. */
export function planRevision(plan: PlanStep[]): string {
  const text = plan.map((s) => [s.name, s.t0C, s.t1C, s.p0Bar, s.p1Bar, s.minutes].join('|')).join(';');
  let h = 0x811c9dc5;
  for (let i = 0; i < text.length; i++) { h ^= text.charCodeAt(i); h = Math.imul(h, 0x01000193) >>> 0; }
  return h.toString(16).padStart(8, '0');
}

export interface CsvRow {
  wall: number;
  elapsedMin: number;
  running: boolean;
  tC: number;
  pBar: number;
  spT: number | null;
  spP: number | null;
  stepName: string;
  runId: string | null;
}

export interface CsvMeta {
  mode: string;
  planName: string;
  plan: PlanStep[];
  tolTK: number | null;
  tolPBar: number | null;
  speed: number | null;
  /** false: subcooling is left blank (the pressure basis is not a known absolute one) */
  subcooling?: boolean;
  /** the run gas's curve; the methane fit when absent */
  equilibrium?: { source: string; teq: (pBar: number) => number | null };
  source?: { runId?: string | null; experimentId?: string | null; mode: string; revision: number | null; filename: string | null; pressureBasis: string | null };
}

/** CSV with a '#'-prefixed metadata block (readable with pandas read_csv(comment='#')) followed by one row per sample. */
export function buildTrajectoryCsv(rows: CsvRow[], meta: CsvMeta): string {
  const runIds = [...new Set(rows.map((r) => r.runId).filter((x): x is string => !!x))];
  const head = [
    `# MH-100 P-T trajectory export (monitoring and planning only; no instrument was commanded)`,
    `# run_id: ${runIds.length ? runIds.join(' ') : 'none (no experiment active)'}`,
    `# data_mode: ${meta.mode}`,
    ...(meta.source ? [
      `# lab_run_id: ${meta.source.runId ?? 'none'}`,
      `# experiment_id: ${meta.source.experimentId ?? 'none'}`,
      `# source_mode: ${meta.source.mode}`,
      `# config_revision: ${meta.source.revision ?? 'none'}`,
      `# source_file: ${meta.source.filename ?? 'n/a'}`,
      `# pressure_basis: ${meta.source.pressureBasis ?? 'unknown'}`,
    ] : []),
    `# plan_name: ${meta.planName}`,
    `# plan_revision: ${meta.plan.length ? planRevision(meta.plan) : "none"}`,
    `# plan_steps: ${meta.plan.map((s) => `${s.name}[${s.t0C}->${s.t1C} C, ${s.p0Bar}->${s.p1Bar} bar, ${s.minutes} min]`).join(' ; ').replace(/,/g, ' ')}`,
    `# tolerance_T_K: ${meta.tolTK ?? 'n/a'}`,
    `# tolerance_P_bar: ${meta.tolPBar ?? 'n/a'}`,
    `# clock_speed_x: ${meta.speed ?? 'n/a (saved run)'}`,
    `# subcooling: ${meta.subcooling === false ? 'blank (pressure basis is not a known absolute basis)' : 'computed from the equilibrium source below'}`,
    `# equilibrium_source: ${(meta.equilibrium?.source ?? EQUILIBRIUM_SOURCE).replace(/,/g, ' ')}`,
    `wall_unix_ms,run_id,plan_elapsed_min,running,step,t_measured_c,p_measured_bar,t_setpoint_c,p_setpoint_bar,dT_k,dP_bar,subcooling_k`,
  ];
  const body = rows.map((r) => [
    r.wall, r.runId ?? '', r.elapsedMin.toFixed(4), r.running, r.stepName.replace(/,/g, ' '), r.tC, r.pBar,
    r.spT ?? '', r.spP ?? '',
    r.spT === null ? '' : (r.tC - r.spT).toFixed(3), r.spP === null ? '' : (r.pBar - r.spP).toFixed(3),
    meta.subcooling === false ? '' : (() => { const teq = (meta.equilibrium?.teq ?? equilibriumTempC)(r.pBar); return teq === null ? '' : (teq - r.tC).toFixed(3); })(),
  ].join(','));
  return [...head, ...body].join('\n') + '\n';
}
