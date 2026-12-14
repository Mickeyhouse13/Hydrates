import type { PtStage, PtStageRecord } from '../types/ptStages';

const stage = (number: number, title: string, role: string, start_s: number | null, end_s: number | null, over: Partial<PtStage> = {}): PtStage => ({
  index: number - 1, number, id: `e${number}`, title, role, status: start_s === null ? 'not reached' : 'confirmed', start_s, end_s, criteria_met_s: null, advanced_s: null,
  t_c: start_s === null ? null : 11, p_bar: start_s === null ? null : 26.5, max_from_plan_k: null, note: null, confirmed_by: null, gaps: { temperature: [], pressure: [] }, evidence: [], ...over });

const t = Array.from({ length: 41 }, (_, i) => i * 30);
/** One CO2 cycle: cooling starts at 300 s, the region is entered at 600 s, and readings are missing from 700 to 800 s. */
export const ptRecord = (over: Partial<PtStageRecord> = {}): PtStageRecord => ({
  available: true, run_id: 'r1', status: 'ended', live: false, source_mode: 'SIMULATION', simulated: true, can_mark: false, zero_utc: '2026-12-14T00:00:00Z',
  time_basis: 'seconds since run start', time_zero_s: 300,
  settings: { start_c: 11.2, hold_c: 3.2, cooling_min: 16, cooling_k_per_min: 0.5, hold_min: 10, t_tol_k: 0.2, p_tol_bar: 0.5, window_s: 60, bench: false,
    pressure_bar: 26.5, design_pressure_bar: 26.5, t_eq_c: 6.2, t_eq_source: 'CO2 model', gas: 'CO2' },
  temperature: { label: 'Rail temperature', location: 'stage rail sensor (not the fluid)', missing: null }, pressure: { label: 'Reactor pressure', missing: null },
  trace: { t_s: t, t_c: t.map((x) => (x > 700 && x < 800 ? null : Math.max(3.2, 11.2 - Math.max(0, x - 300) / 60))), p_bar: t.map(() => 26.5), planned_c: t.map(() => 11.2), n_samples: 41 },
  stages: [
    stage(1, 'Baseline', 'baseline', 0, 60, { evidence: [{ id: 'raman/s1.csv', kind: 'spectrum', path: 'raman/s1.csv', t_s: 20, arrival_time_only: false }] }),
    stage(2, 'Stabilization', 'stabilize', 60, 300), stage(3, 'Cooling', 'cool', 300, 780, { gaps: { temperature: [[690, 810]], pressure: [] } }),
    stage(4, 'Hold and observe', 'hold', 780, 1200), stage(5, 'Finish and review', 'finish', null, null)],
  region: { state: 'entered', reason: null, t_s: 600, t_c: 6.2, p_bar: 26.5, already_inside_at_start: false },
  hydrate: { state: 'not reviewed', last_negative_s: null, first_positive_s: null, candidate_s: 900 },
  equilibrium: { gas: 'CO2', t_c: [1.5, 6.2, 9.8], p_bar: [15, 26.5, 44.5], model: { id: 'm', version: '1', reference: 'CO2 model' } }, ...over });
