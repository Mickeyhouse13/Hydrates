/** Cooling-and-hold runs (backend/mh100_app/pt_stages.py): the live stage check, and the run's stage-marked P-T record. */

export interface PtSettings {
  start_c: number; hold_c: number; cooling_min: number; cooling_k_per_min: number; hold_min: number;
  t_tol_k: number; p_tol_bar: number; window_s: number; bench: boolean;
  /** null for an unpressurized bench test */
  pressure_bar: number | null; design_pressure_bar: number; t_eq_c: number; t_eq_source: string; gas: string;
}

export interface StageChannel {
  state: 'ok' | 'stale' | 'missing'; value: number | null; age_s: number | null; target: number; tolerance: number;
  deviation: number | null; within: boolean; planned_now?: number | null; from_plan?: number | null;
}
export interface StageCheck {
  index: number; role: string; in_stage_s: number; need_s: number | null; bench: boolean; temperature: StageChannel; pressure: StageChannel | null;
  pressure_required: boolean; met: boolean; reasons: string[]; early_end_allowed: boolean;
}

export interface EquilibriumCurve { gas: string; t_c: number[]; p_bar: number[]; model: { id: string; version: string; reference: string } }

export interface PtStageEvidence { id: string; kind: 'spectrum' | 'frame'; path: string | null; t_s: number; arrival_time_only: boolean }
export interface PtStage {
  index: number; number: number; id: string; title: string; role: string; status: string;
  start_s: number | null; end_s: number | null; criteria_met_s: number | null; advanced_s: number | null;
  t_c: number | null; p_bar: number | null; max_from_plan_k: number | null; note: string | null; confirmed_by: string | null;
  gaps: { temperature: [number, number][]; pressure: [number, number][] }; evidence: PtStageEvidence[];
}
export interface PtStageRecord {
  available: true; run_id: string; status: string; live: boolean; settings: PtSettings; source_mode: string; simulated: boolean; can_mark: boolean;
  zero_utc: string | null; time_basis: string; time_zero_s: number | null;
  temperature: { label: string; location: string; missing: string | null }; pressure: { label: string; missing: string | null };
  trace: { t_s: number[]; t_c: (number | null)[]; p_bar: (number | null)[]; planned_c: (number | null)[]; n_samples: number };
  stages: PtStage[];
  region: { state: 'entered' | 'not entered' | 'unavailable'; reason: string | null; t_s: number | null; t_c?: number; p_bar?: number; already_inside_at_start?: boolean };
  hydrate: {
    state: 'detected' | 'not detected' | 'not reviewed' | 'inconclusive' | 'invalid'; outcome?: string; actor?: string | null; utc?: string; detection?: string | null;
    last_negative_s: number | null; first_positive_s: number | null; candidate_s?: number | null;
  };
  equilibrium: EquilibriumCurve | null;
}
export type PtStages = PtStageRecord | { available: false; reason: string };
