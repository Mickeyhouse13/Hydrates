/** Run Control (Step 2) DTOs. One canonical run id; the experiment record is linked, never a second identity. */
import type { StepRecordDTO } from './index';
import type { SourceMode } from './setup';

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
  experiment_id: string | null;
  name: string;
  meta: { gas: string; liquid: string; capillary: { kind?: string; label?: string }; operator: string };
  status: LabRunStatus;
  created_utc: string;
  started_utc: string | null;
  ended_utc: string | null;
  elapsed_s: number | null;
  template: { id: string; name: string; version: string; summary: string; safety_note: string; historical_reference: boolean };
  template_params: Record<string, number>;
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
  events: RunEvent[];
  read_only: boolean;
}

export interface RunError { error: string; code: string; missing?: string[] }
