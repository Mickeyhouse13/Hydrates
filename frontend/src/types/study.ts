/** Study plans (backend/mh100_app/studies.py) and the two readiness levels of a run (GET /api/lab-runs/{id}/readiness). */

export type EvidenceKind = 'raman_spectra' | 'microscope_images' | 'temperature_record' | 'pressure_record';
export type TimeZeroRule = 'stability_zone_entry' | 'step_start' | 'run_start';

export interface StudyGroup { label: string; description?: string | null; capillary_ids: string[]; coating_batch?: string | null }

export interface StudyPlan {
  title: string;
  research_question: string;
  comparison: { factor: string; groups: StudyGroup[]; held_constant?: string | null };
  reuse_cycles: { min: number; max: number | null };
  planned_hold_min: number;
  time_zero: { rule: TimeZeroRule; step_id?: string | null };
  outcomes: { name: string; evidence: EvidenceKind[] }[];
}

export interface Study extends StudyPlan {
  id: string;
  revision: number;
  notes?: string | null;
  created_utc: string;
  closed_utc: string | null;
  runs: number;
  runs_per_group: Record<string, number>;
}

export interface StudyList {
  studies: Study[];
  factors: Record<string, string>;
  time_zero_rules: Record<TimeZeroRule, string>;
  evidence_kinds: Record<EvidenceKind, string>;
}

/** What a run keeps: the plan as it was when the run was created. */
export interface RunStudy { id: string; revision: number; group: string; plan: StudyPlan; snapshot_utc: string }

export type ReadinessState = 'ok' | 'missing' | 'pending';
export interface ReadinessItem { id: string; label: string; state: ReadinessState; reason: string | null }
export interface RunReadiness {
  run_id: string;
  record: { ready: boolean; recorded: boolean; reason: string | null };
  analysis: { ready: boolean; study: { id: string; revision: number; group: string; title: string } | null; items: ReadinessItem[] };
}
