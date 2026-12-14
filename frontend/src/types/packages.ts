/** /api/packages (backend/mh100_app/package_reopen.py): a run package reopened read-only on this computer. */
import type { Eligibility } from './eligibility';
import type { PtStages } from './ptStages';

export interface ReopenedSummary {
  id: string; reopened_utc: string; filename: string | null;
  integrity: { status: 'verified'; evidence_files_checked: number; run_files: number; run_files_checked?: number };
  /** null on a lab computer: a package is only read there */
  home?: HomeState | null;
  run: ReopenedRun;
}
/** The package's run in this computer's home workspace (backend/mh100_app/home_workspace.py). */
export interface HomeState {
  added: boolean; added_utc: string | null; run_id: string | null; other_export_added: boolean;
  dependencies: { used_by: 'figure' | 'kinetics_fit'; id: number; title: string | null; run_id: string; run_name: string | null; in_workspace: boolean }[];
}
export interface WorkspaceResult { status: 'added' | 'already' | 'conflict' | 'not_portable' | 'damaged'; message: string; run_id: string | null; notes?: string[] }
export interface PackageCheck {
  originals: number; changed: string[]; reviewed_here: string[];
  eligibility_differs: { analysis: string; exported: string; here: string | null }[];
}
export interface ReopenedRun {
  run_id: string | null; experiment_id: string | null; title: string | null; serial: string | null; status: string | null;
  source: { mode?: string; bound_revision?: string | null; pressure_basis?: string } | null; protocol: { name: string; version?: string } | null; generated_utc: string | null;
}
export interface PackageVerdict { outcome: string; verdict: string; reason: string; actor?: string | null; utc: string; links?: { kind: string; id?: string; t?: number }[] }
export interface PackageFigure {
  id: number; title: string | null; created_utc: string | null; actor: string | null; data_file: string | null; data_sha256: string | null;
  series: { label: string; run_id: string | null; unit: string | null; t_aligned_s: number[]; values: number[] }[];
}
export interface ReopenedPackage extends ReopenedSummary {
  package_sha256: string; read_only: true; package_version?: number | null;
  software?: { app: string; eligibility_rule: string; figure_recipe: string; libraries: Record<string, string | null> } | null;
  review: { verdicts: PackageVerdict[]; onset_reviews: { action: string; utc: string; actor: string | null; note: string | null }[] };
  onset: { final?: { outcome?: string; found?: boolean; utc?: string | null; censored_at_utc?: string | null; inconclusive_reason?: string; source?: string } } | null;
  eligibility: Eligibility | null;
  /** cooling-and-hold runs: the stage-marked path as exported */
  pt_stages?: PtStages | null;
  evidence: { path: string; kind: string; evidence_id: string | null; acquired_utc: string | null; sha256: string | null; observations: number[] }[];
  figures: PackageFigure[]; missing_artifacts: { artifact: string; reason: string }[]; experiment_files: number; note: string;
}
