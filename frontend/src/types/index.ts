/** Shared types matching backend Pydantic models. */

export type Mode = 'SIMULATION' | 'REPLAY' | 'LIVE';
export type Kind = 'measured' | 'simulated' | 'estimated' | 'inferred';
export type Quality = 'ok' | 'stale' | 'missing' | 'unsupported';

export interface Sample {
  t_s: number;
  channel: string;
  value: number | null;
  sigma?: number | null;
  kind: Kind;
  quality: Quality;
  source: string;
  /** Host wall-clock (unix s) at which a polled instrument's reading was received; absent for other channels. */
  received_unix_s?: number | null;
}

export interface TelemetryFrame {
  t_s: number;
  mode: Mode;
  values: Record<string, Sample>;
  experiment_id: string | null;
  recording: boolean;
  sampled_wall_unix_s?: number | null;
  clock_basis?: string;
  /** Instrument Setup stamps: which configuration revision produced this frame */
  source_mode?: string | null;
  config_revision?: number | null;
  normalized?: import('./setup').NormalizedSample | null;
}

export interface InstrumentStatus {
  id: string;
  name: string;
  kind: string;
  state: string;
  detail: string;
  protocol?: string;
  last_update_s: number | null;
  stale: boolean;
}

export interface ChannelDef {
  id: string;
  label: string;
  unit: string;
  kind: Kind;
  description: string;
  pressure_reference?: string;
  uncertainty_note?: string;
}

export interface Experiment {
  id: string;
  title: string;
  notes: string;
  operator: string;
  mode: Mode;
  status: string;
  created_utc: string;
  started_t_s: number | null;
  stopped_t_s: number | null;
  conditions?: Record<string, unknown>;
}

export interface RamanSpectrum {
  t_s: number;
  x_cm1: number[];
  y: number[];
  kind: Kind;
  source: string;
  source_file_mtime_unix_s?: number | null;
  timestamp_source?: string;
}

export interface RamanClassification {
  label: string;
  kind: Kind;
  evidence: string;
  large_cavity_snr: number;
  resolution_ok: boolean;
  limitations: string[];
}

export interface StatusResponse {
  mode: Mode;
  version: string;
  channels: number;
  uptime_s: number;
  running: boolean;
  experiment_id: string | null;
  recording: boolean;
  recording_fault?: string | null;
  ring_size: number;
  ws_clients: number;
  instruments: InstrumentStatus[];
}

// ---------------------------------------------------------------------------
// Experimental Protocol Explorer
// ---------------------------------------------------------------------------

export type ProtocolId = 'A' | 'B' | 'C' | 'D' | 'E';

export interface ProtocolTemplateMeta {
  id: ProtocolId;
  name: string;
  version: string;
  reference: string;
  historical_reference: boolean;
  validated_for_mh100: boolean;
  summary: string;
  n_steps: number;
  /** false when the template does not apply to the chosen gas (e.g. A, Chen's CH4 table, for CO2) */
  available?: boolean;
  reason?: string;
  gas?: string;
  default_pressure_bar?: number | null;
}

/** What a guest gas supports, from GET /api/protocols/gases. */
export interface GasInfo {
  gas: 'CH4' | 'CO2'; name: string; p_range_bar: [number, number]; curve: string; validation: string;
  default_pressure_bar: number; templates: string[]; chen2017_pressures_bar?: number[];
}

export interface StepTarget {
  t_c: number | null;
  p_bar: number | null;
  label: string;
  t_eq_source: string;
  t_eq_kind: string;
}

export type EvidenceKey =
  | 'microscope_observation'
  | 'raman_confirmation'
  | 'video_analysis'
  | 'temperature_stable'
  | 'pressure_stable'
  | 'equilibrium_replicate'
  | 'operator_confirmation';

export type StepStatus = 'pending' | 'active' | 'completed' | 'skipped';
export type RunStatus = 'not_started' | 'running' | 'paused' | 'ended';

export interface StepRecordDTO {
  id: string;
  /** protocol E only: baseline | stabilize | cool | hold | finish */
  role?: string;
  title: string;
  purpose: string;
  scientific_basis: string;
  target: StepTarget | null;
  measurement_requirements: string[];
  expected_observations: string;
  required_evidence: EvidenceKey[];
  apparatus_note: string;
  historical_reference_only: boolean;
  status: StepStatus;
  started_t_s: number | null;
  completed_t_s: number | null;
  elapsed_s: number | null;
  operator_confirmed: boolean;
  evidence: Record<string, unknown>;
  notes: string;
  deviations: string;
  missing_evidence: string[];
  can_complete: boolean;
}

export interface ProtocolRunDTO {
  run_id: string;
  experiment_id: string | null;
  template: {
    id: ProtocolId;
    name: string;
    version: string;
    reference: string;
    historical_reference: boolean;
    validated_for_mh100: boolean;
    summary: string;
    safety_note: string;
  };
  status: RunStatus;
  current_index: number;
  created_t_s: number;
  ended_t_s: number | null;
  run_notes: string;
  progress: { completed: number; total: number; fraction: number; current_index: number };
  steps: StepRecordDTO[];
}

export interface ComparisonRow {
  dimension: string;
  chen_2017: string;
  mh100: string;
  note: string;
  basis: string;
}
