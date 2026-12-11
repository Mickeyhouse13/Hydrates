/** GET /api/portal/runs/{key}/eligibility (backend/mh100_app/analysis_eligibility.py). */
export type AnalysisKey = 'onset_review' | 'measured_subcooling' | 'induction_statistics' | 'pressure_comparison' | 'front_propagation_rate' | 'planning_estimate';
export interface EligibilityItem {
  analysis: AnalysisKey; label: string; eligible: boolean; reasons: string[]; notes?: string[];
  pressure?: { bar_abs: number | null; source: string | null; verified: boolean }; temperature_basis?: string | null;
  verdict?: { verdict: string; reason: string; by: string | null; utc: string } | null; unit?: string; basis?: 'measured' | 'declared';
}
export interface Eligibility {
  run_id: string | null; experiment_id: string; key: string; eligible: AnalysisKey[]; not_eligible: AnalysisKey[];
  analyses: EligibilityItem[]; onset_outcome: 'onset' | 'censored' | 'inconclusive' | null; note: string;
  evidence: { spectra: number; frames: number; usable_spectra: number; usable_frames: number; unreadable_spectra: string[];
    spectra_without_time: string[]; frames_without_time: string[]; front_marks_timed: number };
}
