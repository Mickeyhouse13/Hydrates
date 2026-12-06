/** Experimental Portal API client (read-only review plus annotations). Never calls an instrument endpoint. */
import type { PortalRecord, PortalRow, PortalTelemetry, PortalEvidence, TimelineItem, PortalError, Annotation } from '../types/portal';

const BASE = import.meta.env.VITE_API_URL || '';

export type Result<T> = { ok: true; data: T } | { ok: false; status: number; error: PortalError };

async function call<T>(method: 'GET' | 'POST', path: string, body?: unknown): Promise<Result<T>> {
  let r: Response;
  try {
    r = await fetch(`${BASE}/api/portal${path}`, {
      method, headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    return { ok: false, status: 0, error: { error: 'Could not reach the server. Your input is kept; try again.', code: 'network' } };
  }
  let data: unknown = null;
  try { data = await r.json(); } catch { /* non-JSON */ }
  if (r.ok) return { ok: true, data: data as T };
  const e = (data ?? {}) as Partial<PortalError>;
  return { ok: false, status: r.status, error: { error: e.error ?? `Request failed (${r.status})`, code: e.code ?? 'http' } };
}

export const portalApi = {
  list: (p: { q?: string; source?: string; status?: string } = {}) => {
    const qs = new URLSearchParams(Object.entries(p).filter(([, v]) => v) as [string, string][]).toString();
    return call<{ runs: PortalRow[]; total: number }>('GET', `/runs${qs ? `?${qs}` : ''}`);
  },
  record: (key: string) => call<{ record: PortalRecord }>('GET', `/runs/${encodeURIComponent(key)}`),
  telemetry: (key: string, offset = 0, limit = 500) => call<PortalTelemetry>('GET', `/runs/${encodeURIComponent(key)}/telemetry?offset=${offset}&limit=${limit}`),
  evidence: (key: string) => call<{ evidence: PortalEvidence[] }>('GET', `/runs/${encodeURIComponent(key)}/evidence`),
  timeline: (key: string) => call<{ timeline: TimelineItem[] }>('GET', `/runs/${encodeURIComponent(key)}/timeline`),
  addNote: (key: string, text: string, request_id: string) =>
    call<{ annotation: Annotation; record: PortalRecord; duplicate: boolean }>('POST', `/runs/${encodeURIComponent(key)}/notes`, { text, request_id }),
  addFlag: (key: string, text: string, request_id: string, flag_type = 'missing_evidence') =>
    call<{ annotation: Annotation; record: PortalRecord; duplicate: boolean }>('POST', `/runs/${encodeURIComponent(key)}/flags`, { text, flag_type, request_id }),
  resolveFlag: (key: string, id: number) =>
    call<{ annotation: Annotation; record: PortalRecord }>('POST', `/runs/${encodeURIComponent(key)}/flags/${id}/resolve`),
  evidenceUrl: (key: string, path: string) => `${BASE}/api/portal/runs/${encodeURIComponent(key)}/evidence/file?path=${encodeURIComponent(path)}`,
  packageUrl: (key: string) => `${BASE}/api/portal/runs/${encodeURIComponent(key)}/package`,
};
