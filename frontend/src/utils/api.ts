import type { GasInfo } from '../types';
/** API client for the MH-100 backend. */

const BASE = import.meta.env.VITE_API_URL || '';

export async function get<T>(path: string, params?: Record<string, string | number | boolean>): Promise<T> {
  const url = new URL(`${BASE}${path}`, window.location.origin);
  if (params) Object.entries(params).forEach(([k, v]) => url.searchParams.set(k, String(v)));
  const r = await fetch(url.toString());
  if (!r.ok) throw new Error(`${r.status} ${r.statusText}`);
  return r.json();
}

export async function post<T>(path: string, body?: unknown): Promise<T> {
  const r = await fetch(`${BASE}${path}`, {
    method: 'POST',
    headers: body ? { 'Content-Type': 'application/json' } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) throw new Error(`${r.status} ${r.statusText}`);
  return r.json();
}

/** POST that, on failure, throws the server's own message ({"error": ...}) rather than the bare status. */
export async function postChecked<T>(path: string, body?: unknown, method: 'POST' | 'PUT' = 'POST'): Promise<T> {
  const r = await fetch(`${BASE}${path}`, {
    method, headers: body ? { 'Content-Type': 'application/json' } : {}, body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`;
    try { const j = await r.json(); if (j && typeof j.error === 'string') msg = j.error; } catch { /* not JSON */ }
    throw new Error(msg);
  }
  return r.json();
}

export async function del<T>(path: string): Promise<T> {
  const r = await fetch(`${BASE}${path}`, { method: 'DELETE' });
  if (!r.ok) throw new Error(`${r.status} ${r.statusText}`);
  return r.json();
}

export function videoStreamUrl(): string {
  return `${BASE}/api/video/stream`;
}

export function videoFrameUrl(): string {
  return `${BASE}/api/video/frame`;
}

export function csvExportUrl(eid: string): string {
  return `${BASE}/api/experiments/${eid}/export/csv`;
}

// ---------------------------------------------------------------------------
// Protocol Explorer — thin wrappers over get/post for readability in pages
// ---------------------------------------------------------------------------

export const protocolApi = {
  listTemplates: (gas?: string) => get<{ templates: unknown[] }>('/api/protocols/templates', gas ? { gas } : undefined),
  gases: () => get<{ gases: GasInfo[] }>('/api/protocols/gases'),
  previewTemplate: (id: string, params: Record<string, string | number | boolean>) =>
    get<unknown>(`/api/protocols/templates/${id}`, params),
  chenPressures: () => get<{ pressures_bar: number[] }>('/api/protocols/pressures/chen2017'),
  comparison: (params: Record<string, string | number>) =>
    get<{ rows: unknown[] }>('/api/protocols/comparison', params),
  listRuns: () => get<{ runs: unknown[] }>('/api/protocols/runs'),
  createRun: (body: Record<string, unknown>) => post<{ run: unknown }>('/api/protocols/runs', body),
  getRun: (runId: string) => get<{ run: unknown }>(`/api/protocols/runs/${runId}`),
  start: (runId: string) => post<{ run: unknown }>(`/api/protocols/runs/${runId}/start`),
  pause: (runId: string) => post<{ run: unknown }>(`/api/protocols/runs/${runId}/pause`),
  resume: (runId: string) => post<{ run: unknown }>(`/api/protocols/runs/${runId}/resume`),
  end: (runId: string, finalNotes?: string) => post<{ run: unknown }>(`/api/protocols/runs/${runId}/end`, { final_notes: finalNotes }),
  next: (runId: string) => post<{ run: unknown }>(`/api/protocols/runs/${runId}/next`),
  previous: (runId: string) => post<{ run: unknown }>(`/api/protocols/runs/${runId}/previous`),
  goto: (runId: string, index: number) => post<{ run: unknown }>(`/api/protocols/runs/${runId}/goto?index=${index}`),
  attachEvidence: (runId: string, evidenceKey: string, payload: unknown, stepIndex?: number) =>
    post<{ run: unknown }>(`/api/protocols/runs/${runId}/evidence`, { evidence_key: evidenceKey, payload, step_index: stepIndex }),
  confirm: (runId: string, operatorConfirmed: boolean, notes?: string, deviations?: string) =>
    post<{ run: unknown }>(`/api/protocols/runs/${runId}/confirm`, { operator_confirmed: operatorConfirmed, notes, deviations }),
  skip: (runId: string, reason: string) => post<{ run: unknown }>(`/api/protocols/runs/${runId}/skip`, { reason }),
  addNote: (runId: string, note: string, stepIndex?: number) =>
    post<{ run: unknown }>(`/api/protocols/runs/${runId}/note`, { note, step_index: stepIndex }),
  deleteRun: (runId: string) => del<{ deleted: string }>(`/api/protocols/runs/${runId}`),
  exportJsonUrl: (runId: string) => `${BASE}/api/protocols/runs/${runId}/export/json`,
  exportCsvUrl: (runId: string) => `${BASE}/api/protocols/runs/${runId}/export/csv`,
  exportSummaryUrl: (runId: string) => `${BASE}/api/protocols/runs/${runId}/export/summary`,
  equilibriumAnalysis: (runId: string) => get<{ analysis: Record<string, unknown> }>(`/api/protocols/runs/${runId}/equilibrium_analysis`),
};

// ---------------------------------------------------------------------------
// Kinetics & Figure Studio
// ---------------------------------------------------------------------------

export interface FigureSeries {
  name: string;
  x: number[];
  y: number[];
  provenance?: string;
  style?: 'line' | 'points' | 'marker';
}

export interface FigureData {
  fig_id: string;
  title: string;
  x_label?: string;
  y_label?: string;
  series?: FigureSeries[];
  rows?: Record<string, unknown>[];
  notes: string[];
  n_comparable?: number;
  rms_residual_vs_benchmark_um_s?: number | null;
}

export interface MH100FitResult {
  K: number;
  n: number;
  sigma_K: number;
  sigma_n: number;
  r_squared: number;
  n_points: number;
  used_measurement_uncertainty: boolean;
  points: { subcooling_k: number; measured_v_um_s: number; predicted_v_um_s: number; residual_um_s: number }[];
  source: string;
  pressure_bar?: number;
  skipped_runs?: string[];
}

export const kineticsApi = {
  listFigures: () => get<{ figures: { id: string; title: string; requires_run_data: boolean }[] }>('/api/kinetics/figures'),
  getFigure: (figId: string, params: Record<string, string | number>) =>
    get<{ figure: FigureData }>(`/api/kinetics/figures/${figId}`, params),
  exportUrl: (figId: string, fmt: string, params: Record<string, string | number>) => {
    const url = new URL(`${BASE}/api/kinetics/figures/${figId}/export/${fmt}`, window.location.origin);
    Object.entries(params).forEach(([k, v]) => url.searchParams.set(k, String(v)));
    return url.toString();
  },
  track: (t_s: number[], x_um: number[], x_sigma_um?: number) =>
    post<{ fit: Record<string, unknown>; evidence_payload: Record<string, unknown> }>('/api/kinetics/track', { t_s, x_um, x_sigma_um }),
  mh100Fit: (body: { pressure_bar?: number; run_ids?: string[]; points?: Record<string, number>[] }) =>
    post<{ fit: MH100FitResult }>('/api/kinetics/mh100_fit', body),
};
