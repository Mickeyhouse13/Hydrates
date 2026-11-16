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
}

export interface TelemetryFrame {
  t_s: number;
  mode: Mode;
  values: Record<string, Sample>;
  experiment_id: string | null;
  recording: boolean;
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
}

export interface RamanSpectrum {
  t_s: number;
  x_cm1: number[];
  y: number[];
  kind: Kind;
  source: string;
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
  uptime_s: number;
  running: boolean;
  experiment_id: string | null;
  recording: boolean;
  ring_size: number;
  ws_clients: number;
  instruments: InstrumentStatus[];
}
