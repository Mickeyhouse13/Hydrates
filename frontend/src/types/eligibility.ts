/** GET /api/portal/runs/{key}/eligibility (backend/mh100_app/analysis_eligibility.py, rule eligibility-3). One rule, shown alike in
 *  Run Review, the analysis tabs, study cohorts and exports. */
export type AnalysisKey = 'detectable_onset' | 'front_propagation_rate' | 'measured_subcooling' | 'induction_statistics' | 'planning_estimate';
export type EligibilityStatus = 'eligible' | 'not_eligible' | 'needs_review';
export interface EvidenceRef { kind: 'spectrum' | 'frame' | 'event' | 'moment'; id?: string; t?: number; utc?: string | null; label?: string | null }
export interface EligibilityReason { code: string; text: string; evidence: EvidenceRef[] }
export interface Coverage { assessed: boolean; ok: boolean; reason?: string; n?: number; max_gap_s?: number; gap_limit_s?: number;
  gaps: { from_t: number; to_t: number; s: number }[]; median_bar_abs?: number | null }
export interface EligibilityItem {
  analysis: AnalysisKey; label: string; status: EligibilityStatus; eligible: boolean; codes: string[]; reasons: EligibilityReason[];
  rule_version: string; notes?: string[];
  /** front_propagation_rate: the saved fit that was judged (the newest) */
  analysis_id?: number;
  result?: 'event' | 'right_censored' | null;
  verdict?: { verdict: string; reason: string; actor: string | null; utc: string; revision?: number; detection?: string | null; detection_label?: string | null;
    confidence?: string | null; method?: string | null; category?: string | null;
    bracket?: { from_utc: string | null; to_utc: string | null; lower_bound?: string; note: string } | null;
    censored_at?: { utc: string | null; evidence?: EvidenceRef } | null } | null;
  induction_time?: { available: boolean; reason: string | null; time_zero_utc: string | null; rule: string };
  rejected_candidates?: { id: string | null; reason: string; category: string | null; actor: string | null; utc: string }[];
  rate?: { v_um_s: number; sigma_total_um_s: number; ci95_halfwidth_um_s: number; uncertainty_basis: string; calibration_reference?: string | null };
  fit_interval?: { t_from_s: number | null; t_to_s: number | null }; n_points?: number | null;
  coverage?: { pressure?: Coverage; temperature?: Coverage };
  equilibrium_model?: { gas: string; id: string; version: string; reference: string } | null;
  pressure?: { bar_abs: number | null; source: string | null; verified: boolean; basis?: string | null; uncertainty?: { pressure_bar: number; subcooling_k: number; basis: string } | null };
  temperature?: { channel: string; label: string; location: string };
  basis?: 'measured' | 'declared'; inputs?: { name: string; value_bar_abs?: number | null; provenance: string | null }[];
}
export interface Eligibility {
  rule_version: string; run_id: string | null; experiment_id: string; key: string;
  source: { mode: string; simulated: boolean; label: string }; run_status: string; review_outcome: string;
  time_zero: { rule: string; step_id: string | null; defined_by: string; available: boolean; utc: string | null; reason: string | null };
  window: { from_utc: string | null; to_utc: string | null; basis: string };
  cohort: { included: boolean; reasons: EligibilityReason[]; codes: string[]; rule: string };
  eligible: AnalysisKey[]; not_eligible: AnalysisKey[]; needs_review: AnalysisKey[];
  analyses: EligibilityItem[]; onset_outcome: 'onset' | 'censored' | 'inconclusive' | null; note: string;
  evidence: { spectra: number; frames: number; usable_spectra: number; usable_frames: number; unreadable_spectra: string[];
    spectra_without_time: string[]; frames_without_time: string[]; front_marks_timed: number };
}
