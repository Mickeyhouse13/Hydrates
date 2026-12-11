/** GET /api/run-review/runs/{key} and POST …/outcomes (backend/mh100_app/run_review.py). Times are unix seconds (UTC). */

export type Verdict = 'onset_confirmed' | 'no_onset' | 'inconclusive' | 'invalid';
export type ReviewStatus = 'not_reviewed' | 'partly_reviewed' | 'reviewed';
export type LinkKind = 'spectrum' | 'frame' | 'event' | 'moment';

export interface Observation {
  id: string; t: number | null; utc: string | null; time_basis: string | null; arrival_time_only: boolean; file: string;
  origin?: string | null; sample_location?: unknown;
}
export interface ReviewEvent { id: string; t: number; utc: string; kind: string; label: string; step_index?: number | null }
export interface ReviewLink { kind: LinkKind; id?: string; t?: number; utc?: string | null; label?: string | null }
export interface PlacedObservation { kind: 'spectrum' | 'frame'; id: string; t: number; utc: string | null; arrival_time_only: boolean }

export interface OutcomeReview {
  outcome: string; verdict: Verdict; reason: string; links: ReviewLink[]; utc: string; actor: string | null; study: string | null;
  onset_observation?: PlacedObservation; bracket?: { from_t: number | null; from_utc: string | null; to_t: number; to_utc: string | null; note: string };
  last_usable_observation?: PlacedObservation; censored_at?: { t: number; utc: string | null };
}
export interface ReviewOutcome { name: string; evidence: string[]; current: OutcomeReview | null; history: OutcomeReview[] }

export interface Series { label: string | null; unit: string; points: [number, number][]; reason?: string }

export interface ReviewBundle {
  key: string; run_id: string | null; experiment_id: string; name: string; status: string;
  study: { id: string; group: string; revision: number; title: string } | null;
  axis: { from_t: number | null; to_t: number | null; from_utc: string | null; to_utc: string | null; run_start_t: number | null; run_end_t: number | null; clock: string };
  series: { temperature: Series; pressure: Series; available: boolean; reason: string | null };
  spectra: Observation[]; frames: Observation[]; events: ReviewEvent[];
  automatic: { available: boolean; reason?: string; found?: boolean; t?: number; utc?: string; evidence_id?: string; bracket_from_utc?: string | null;
    confidence?: string; flags?: string[]; candidate?: { utc: string; evidence_id: string; note: string } | null; last_spectrum_utc?: string | null } | null;
  outcomes: ReviewOutcome[];
  verdicts: Record<Verdict, string>;
  review_status: ReviewStatus;
}
