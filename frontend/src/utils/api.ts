/** API client for the MH-100 backend. */

const BASE = import.meta.env.VITE_API_URL || '';

export async function get<T>(path: string, params?: Record<string, string | number>): Promise<T> {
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
  listTemplates: () => get<{ templates: unknown[] }>('/api/protocols/templates'),
  previewTemplate: (id: string, params: Record<string, string | number>) =>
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
