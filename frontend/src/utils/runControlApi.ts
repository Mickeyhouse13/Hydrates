/** Run Control API client. Returns the JSON body of 4xx responses too: the server's error codes drive the UI. */
import type { LabRun, RunError } from '../types/runControl';

const BASE = import.meta.env.VITE_API_URL || '';

export type RunResult = { ok: true; run: LabRun; duplicate: boolean } | { ok: false; status: number; error: RunError };

async function call(method: 'GET' | 'POST', path: string, body?: unknown): Promise<RunResult> {
  let r: Response;
  try {
    r = await fetch(`${BASE}/api/lab-runs${path}`, {
      method, headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    return { ok: false, status: 0, error: { error: 'Could not reach the server. Your input is kept; try again.', code: 'network' } };
  }
  let data: { run?: LabRun; duplicate?: boolean; error?: string; code?: string; missing?: string[] } | null = null;
  try { data = await r.json(); } catch { /* non-JSON error */ }
  if (r.ok && data?.run) return { ok: true, run: data.run, duplicate: !!data.duplicate };
  return { ok: false, status: r.status, error: { error: data?.error ?? `Request failed (${r.status})`, code: data?.code ?? 'http', missing: data?.missing } };
}

export const runApi = {
  get: (id: string) => call('GET', `/${id}`),
  active: async (): Promise<LabRun | null | 'error'> => {
    try {
      const r = await fetch(`${BASE}/api/lab-runs/active`);
      if (!r.ok) return 'error';
      return ((await r.json()) as { run: LabRun | null }).run;
    } catch { return 'error'; }
  },
  create: (body: Record<string, unknown>) => call('POST', '', body),
  checklist: (id: string, item: string, confirmed: boolean) => call('POST', `/${id}/checklist`, { item, confirmed }),
  start: (id: string) => call('POST', `/${id}/start`),
  pause: (id: string) => call('POST', `/${id}/pause`),
  resume: (id: string) => call('POST', `/${id}/resume`),
  finish: (id: string, final_notes?: string) => call('POST', `/${id}/finish`, { final_notes }),
  confirmStep: (id: string, body: Record<string, unknown>) => call('POST', `/${id}/steps/confirm`, body),
  stepNav: (id: string, action: 'next' | 'previous' | 'goto' | 'skip', body: Record<string, unknown> = {}) =>
    call('POST', `/${id}/steps/${action}`, body),
  /** imported data only: mark where a cooling-and-hold stage starts on the record */
  stageMark: (id: string, step_index: number, t_s: number) => call('POST', `/${id}/stage-marks`, { step_index, t_s }),
  gaugeReading: (id: string, body: { gauge_id: string; value: number; barometric_bar: number | null; read_by: string; request_id: string }) => call('POST', `/${id}/gauge-readings`, body),
  withdrawGaugeReading: (id: string, reading: number, reason: string) => call('POST', `/${id}/gauge-readings/${reading}/withdraw`, { reason }),
  note: (id: string, note: string, request_id: string) => call('POST', `/${id}/notes`, { note, request_id }),
};
