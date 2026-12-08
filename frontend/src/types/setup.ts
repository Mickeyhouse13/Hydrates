/** Instrument Setup / normalized sample contract (mirrors backend/mh100_app/source_config.py). */
export type SourceMode = 'SIMULATION' | 'CSV_IMPORT' | 'LAB_CONTROLLER';
export type PressureBasis = 'absolute' | 'gauge' | 'unknown';
export type CalStatus = 'corrected' | 'not_corrected' | 'unknown';

export interface NormalizedSample {
  source_mode: SourceMode;
  config_revision: number | null;
  seq: number | null;
  /** seconds since the start of the source (elapsed column, first timestamp, or the stream start) */
  elapsed_s: number | null;
  /** timestamp stored in the imported file (UTC); null for the simulator */
  source_timestamp_utc: string | null;
  /** when the stream delivered the sample; null for historical (file) samples */
  delivered_unix_s: number | null;
  rail_temperature_c: number;
  upstream_pressure_bar: number;
  pressure_basis: PressureBasis;
  kind: 'simulated' | 'imported';
  source_row?: number;
  raw?: { time: string; temperature: number; pressure: number };
}

export interface Issue {
  level: 'error' | 'warning';
  code: string;
  message: string;
  row: number | null;
  line: number | null;
  column: string | null;
  value: string | null;
}

export interface ValidationSummary {
  n_rows: number | null;
  n_valid: number;
  n_invalid_rows: number;
  n_missing_values: number;
  first_source_timestamp_utc: string | null;
  last_source_timestamp_utc: string | null;
  first_elapsed_s: number | null;
  last_elapsed_s: number | null;
  streaming?: boolean;
  delimiter?: string;
}

export interface ChannelCal { reference: string; status: CalStatus; correction_applied_by_app?: boolean }

export interface ConfigDoc {
  mode: SourceMode;
  source: { filename: string | null; sha256?: string; generator?: string; headers?: string[]; n_rows?: number };
  channel_mapping: { time: string; rail_temperature: string; upstream_pressure: string };
  source_units: { temperature: string; pressure: string; elapsed: string | null };
  normalized_units: { rail_temperature: string; upstream_pressure: string };
  timestamp_basis: { kind: 'elapsed' | 'timestamp'; unit?: string; timezone_for_naive?: string | null; stored_as?: string };
  pressure_basis: PressureBasis;
  equilibrium_gate: { usable: boolean; reason: string };
  calibration: Record<string, ChannelCal>;
  n_samples?: number;
}

export interface ActiveConfig {
  revision: number;
  created_utc: string;
  activated_utc: string | null;
  mode: SourceMode;
  n_samples: number;
  config: ConfigDoc;
}

export interface TestResult {
  ok: boolean;
  issues: Issue[];
  summary: ValidationSummary;
  headers: string[];
  preview: NormalizedSample[];
  preview_truncated?: boolean;
  last_sample: NormalizedSample | null;
  config: ConfigDoc | null;
}

export interface InspectInfo {
  ok: boolean;
  issues: Issue[];
  filename?: string;
  delimiter?: string;
  headers?: string[];
  n_rows?: number;
  sample_rows?: string[][];
  sha256?: string;
  suggested?: { time_column: string | null; temperature_column: string | null; pressure_column: string | null };
}

export interface CsvDraft {
  filename: string;
  content: string;
  time_column: string | null;
  time_kind: 'elapsed' | 'timestamp';
  elapsed_unit: 's' | 'min' | 'h';
  timezone: string | null;
  temperature_column: string | null;
  temperature_unit: 'degC' | 'K' | 'degF' | null;
  pressure_column: string | null;
  pressure_unit: 'bar' | 'mbar' | 'kPa' | 'MPa' | 'Pa' | 'psi' | null;
  pressure_basis: PressureBasis;
}

export interface SourceDraft {
  mode: SourceMode;
  csv?: CsvDraft;
  calibration: Record<string, { reference: string; status: CalStatus }>;
  idempotency_key?: string;
}

export type SourceStatus = 'no-source' | 'loading' | 'receiving' | 'waiting' | 'stalled' | 'loaded' | 'error';
export type Transport = 'connecting' | 'connected' | 'disconnected';
