/** Shapes returned by /api/onset and /api/capillaries (backend/mh100_app/onset.py, capillaries.py). */

export interface Capillary {
  id: string; coating: 'none' | 'SBA-15' | 'SBA-16' | 'other'; coating_name?: string | null; coating_method?: string | null; coating_batch?: string | null;
  inner_diameter_um?: number | null; coating_thickness_um?: number | null; pore_size_nm?: number | null; bet_area_m2_g?: number | null;
  contact_angle_deg?: number | null; prepared_on?: string | null; notes?: string | null;
  runs: number; last_run: { run_id: string; name: string | null; created_utc: string | null } | null;
}
export interface CapillaryList {
  capillaries: Capillary[]; coatings: string[];
  numbers: { key: string; label: string; unit: string; min: number; max: number }[];
}

export interface OhPoint { t: number | null; evidence_id: string; ratio: number | null; z: number | null; peak: boolean | null; baseline: boolean; segment?: number }
export interface SettingChange { setting: string; from: string | number | null; to: string | number | null }
/** O-H spectra of one location taken with the same ratio-changing settings, analysed on their own. */
export interface OhSegment {
  index: number; n: number; from_t: number | null; to_t: number | null; status: string; settings: Record<string, string | number | null>;
  changed: SettingChange[]; baseline_n?: number | null; baseline?: string | null; baseline_median?: number | null; noise_scale?: number | null;
}
export interface SettingsChangeEvent {
  location: string; window: 'oh' | 'co2' | 'other'; t: number; utc: string | null; evidence_id: string; changes: SettingChange[]; splits_oh: boolean;
}
export interface Co2Point { t: number | null; evidence_id: string; state: 'gas' | 'aqueous_or_hydrate' | 'between' }
export interface TrackOnset {
  t: number | null; evidence_id: string; bracket_from_t: number | null; indicator: 'oh_ratio' | 'co2';
  confidence: string; corroborated_by: string[];
}
export interface Track {
  key: string; label: string; n_spectra: number;
  indicators: {
    oh_ratio: { n: number; status: string; series: OhPoint[]; segments?: OhSegment[]; baseline_n?: number; baseline?: string; baseline_median?: number | null; noise_scale?: number | null };
    co2: { n: number; status: string; series: Co2Point[] };
  };
  onset?: TrackOnset;
}
export type ReviewAction = 'confirm' | 'reject' | 'set' | 'no_onset' | 'inconclusive' | 'clear';
export interface Review { action: ReviewAction; utc: string; actor: string | null; note: string | null; evidence_id?: string; t?: number; last_usable_evidence_id?: string; last_usable_t?: number }
/** Pressure-derived values computed on a declared (unverified) pressure: for planning only, never measured. */
export interface PlanningEstimate { hold_subcooling_k?: number | null; induction_s?: number | null; induction_bracket_s?: [number | null, number | null]; subcooling_k?: number | null; observed_without_onset_s?: number | null; pressure_bar: number | null; pressure_source: string; why_not_measured: string[] }
export interface FinalOnset {
  source: 'automatic' | 'operator'; found: boolean; censored: boolean; outcome?: 'onset' | 'censored' | 'inconclusive'; reviewed?: boolean;
  inconclusive_reason?: string; censor_basis?: string; last_usable_evidence_id?: string; planning_estimate?: PlanningEstimate; action?: string; by?: string | null; at?: string; note?: string | null;
  t?: number | null; utc?: string | null; bracket_from_t?: number | null; bracket_from_utc?: string | null; evidence_id?: string | null;
  confidence?: string; stale?: string; induction_s?: number | null; induction_bracket_s?: [number | null, number | null];
  induction_note?: string; temperature_c?: number | null; subcooling_k?: number | null; subcooling_vs_pore_k?: number | null;
  censored_at_utc?: string | null; observed_without_onset_s?: number | null;
}
export interface OnsetResult {
  run_id: string | null; experiment_id: string; name: string;
  capillary: { registry_id?: string | null; label?: string | null; coating?: string | null; coating_name?: string | null; pore_size_nm?: number | null; cycle?: number | null; coating_label: string };
  conditions: {
    gas: string | null; gas_recorded: string | null; pressure: { bar_abs: number | null; source: string; n: number; verified?: boolean; reason?: string | null };
    measured?: boolean; planning_only_reasons?: string[]; temperature_basis?: string | null;
    t_eq_c: number | null; t_enter: number | null; t_enter_utc: string | null; already_inside_at_start?: boolean; reasons: string[]; temperature_label: string | null;
  };
  confinement: { shift_k: number; shift_range_k: [number, number]; t_eq_pore_c: number; basis: string } | null;
  auto: {
    method: string; found: boolean; t?: number; utc?: string; evidence_id?: string; track?: string; bracket_from_utc?: string | null;
    confidence?: string; corroborated_by?: string[]; temperature_c?: number | null; flags?: string[]; locations_with_onset?: number;
    candidate?: { utc: string | null; evidence_id: string; track: string; note: string };
  };
  review: Review | null; reviews: Review[]; final: FinalOnset; tracks: Track[]; settings_changes?: SettingsChangeEvent[];
  thresholds: { z_on: number; persist: number; min_baseline: number; oh_floor_rel: number; oh_peak_snr: number; co2_split_cm1: [number, number] };
  last_spectrum_utc: string | null;
}
export interface CompareRow {
  run_id: string; name: string; created_utc: string | null; coating: string; capillary: string | null; cycle: number | null; gas: string | null;
  pressure_bar: number | null; pressure_source: string; t_eq_c: number | null; found: boolean; source: string; confidence: string | null;
  censored: boolean; onset_utc: string | null; induction_s: number | null; induction_bracket_s: [number | null, number | null] | null;
  observed_without_onset_s: number | null; subcooling_k: number | null; subcooling_vs_pore_k: number | null; flags: string[];
}
export interface Compare {
  runs: CompareRow[]; method: string; note: string;
  by_coating: { coating: string; runs: number; with_onset: number; censored: number; median_induction_s: number | null }[];
}

/** GET /api/onset/statistics: induction-time survival statistics by group. */
export interface KmStep { t: number; n_risk: number; events: number; s: number; lo: number; hi: number; se: number | null }
export interface StatsGroup {
  group: string; coating: string; subcooling_bin_k: [number, number] | null; n: number; events: number; censored: number; run_ids: string[];
  km: { steps: KmStep[]; censored_times: number[]; median_s: number | null; median_ci_s: (number | null)[]; median_range_s: (number | null)[] };
  exponential: { events: number; lambda: number | null; lambda_ci: (number | null)[]; mean_s: number | null; mean_ci: (number | null)[]; method: string };
  weibull: { events: number; k: number | null; k_ci: (number | null)[]; scale_s?: number | null; note: string };
  j_v_m3_s?: number; j_v_ci?: number[]; j_a_m2_s?: number; j_a_ci?: number[];
  n_without_length: number; subcooling_range_k: [number, number] | null; lower_bound_runs: number;
  planning: { runs_needed_for_20pct: number | null; events_needed: number | null } | null;
}
export interface LogRankTest {
  subcooling_bin_k: [number, number] | null; chi2: number | null; df: number; p: number | null;
  groups: { group: string; observed: number; expected: number }[]; pairwise: { groups: string[]; chi2: number | null; p: number | null }[];
}
export interface StatsResult {
  gas: string | null; group_by: string; subcooling_bin_k: number | null; include: string; method: string;
  groups: StatsGroup[]; log_rank: LogRankTest[]; guards: string[]; excluded: { run_id: string; reason: string }[];
  cnt_trend: Record<string, { n_bins: number; slope_k: number; intercept: number; r2: number; note: string; sigma_eff_j_m2?: number }>;
  notes: string[];
}

/** GET /api/kinetics/reviewed-comparison: induction-time statistics from Run Review verdicts only. */
export interface ReviewedRun {
  run_id: string; name: string | null; verdict: 'onset_confirmed' | 'no_onset'; reason: string; reviewed_by: string | null; reviewed_utc: string;
  induction_s: number | null; induction_bracket_s: [number, number] | null; bracket_width_s: number | null; observed_without_onset_s: number | null;
  hold_subcooling_k: number | null; pressure_bar: number | null; pressure_source: string | null; capillary: string | null; cycle: number | null;
  study: string | null; study_group: string | null; evidence_links: { kind: string; id?: string; t?: number }[]; t_enter_utc: string | null;
  induction_note: string | null;
}
export interface ReviewedGroup extends StatsGroup {
  pressure_bin_bar: [number, number] | null; pressure_range_bar: [number, number] | null; factors: Record<string, string> | null;
  runs: ReviewedRun[]; bracket_width_s: { max: number; median: number } | null;
  thermal_history: { hold_subcooling_k: [number, number] | null; n_lower_bound: number };
  n_capillaries?: number; repeated_capillaries?: string[];
}
export interface ReviewedComparisonResult extends Omit<StatsResult, 'groups' | 'excluded' | 'log_rank'> {
  groups: ReviewedGroup[]; pressure_bin_bar: number | null; outcome: string; study: string | null; source: string; n_reviewed_used: number;
  log_rank: (LogRankTest & { pressure_bin_bar: [number, number] | null })[];
  excluded: { run_id: string; reason: string; name?: string | null; study?: string | null; verdict?: string | null; codes?: string[]; simulated?: boolean }[];
  eligibility_rule?: string; include_simulated?: boolean; cohort_rule?: string;
  n_capillaries?: number; matching?: { declared: string[]; measured: string[] }; km_note?: string;
}
