/** Run Control (Step 2) DTOs. One canonical run id; the experiment record is linked, never a second identity. */
import type { GaugeState } from './gauge';
import type { StepRecordDTO } from './index';
import type { SourceMode } from './setup';
import type { RunStudy } from './study';
import type { StageCheck } from './ptStages';

export type LabRunStatus = 'not_started' | 'running' | 'paused' | 'ended' | 'interrupted';

export interface ChecklistItem {
  id: string;
  label: string;
  auto: boolean;
  ok: boolean;
  reason?: string | null;
  confirmed_utc?: string | null;
}

export interface RunEvent {
  id: number;
  run_id: string;
  ts_utc: string;
  kind: string;
  step_index: number | null;
  detail: Record<string, unknown>;
}

export interface RunSource {
  bound_revision: number;
  active_revision: number | null;
  mismatch: boolean;
  mode: SourceMode;
  label: string;
  filename: string | null;
  pressure_basis: string | null;
  timestamp_basis: { kind?: string; unit?: string; stored_as?: string } | null;
  calibration: Record<string, { reference?: string | null; status?: string }>;
  n_samples: number | null;
  config_hash: string | null;
}

export interface LabRun {
  run_id: string;
  /** MH100-YYYYMMDD-HHMMSSZ-NNNN: creation date, UTC time and running number */
  serial?: string | null;
  experiment_id: string | null;
  name: string;
  meta: { gas: string; liquid: string; capillary: { kind?: string; label?: string; registry_id?: string | null; coating?: string | null; pore_size_nm?: number | null; cycle?: number | null }; operator: string; stage_revision?: { id: string; label: string; n_files: number; manifest_sha256: string; status: string; captured_utc: string } | null; study?: RunStudy | null };
  status: LabRunStatus;
  created_utc: string;
  started_utc: string | null;
  ended_utc: string | null;
  elapsed_s: number | null;
  template: { id: string; name: string; version: string; summary: string; safety_note: string; historical_reference: boolean };
  template_params: Record<string, number | boolean>;
  protocol: { current_index: number; steps: StepRecordDTO[]; progress: { completed: number; total: number } } | null;
  current_index: number | null;
  source: RunSource;
  checklist: ChecklistItem[];
  actions: {
    confirm_checklist: boolean; start: boolean; pause: boolean; resume: boolean; finish: boolean;
    step_actions: boolean; notes: boolean; reasons: Record<string, string | null>;
  };
  recording: { active: boolean; fault: string | null; foreign_samples_skipped: number };
  app_mode: string;
  scope: { allowed_modes: string[]; hardware_commands: boolean; note: string };
  /** protocol E while it records: the measured check of the stage in progress */
  stage_check?: StageCheck | null;
  events: RunEvent[];
  /** pressure read by eye from a gauge; null on imported runs */
  gauge?: GaugeState | null;
  read_only: boolean;
  /** Imported-data review sessions only: what the reviewed saved revision contains (no new samples are recorded). */
  review_summary: {
    source_revision: number; n_samples: number; first_source_timestamp_utc?: string | null; last_source_timestamp_utc?: string | null;
    rail_temperature_c?: { min: number; max: number } | null; upstream_pressure_bar?: { min: number; max: number } | null;
  } | null;
}

export interface RunError { error: string; code: string; missing?: string[] }
