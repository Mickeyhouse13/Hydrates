/** Instrument Setup API client. Unlike utils/api.ts it returns the JSON body of 4xx responses, because the
 * server's row-specific validation issues are the point of those responses. */
import type { ActiveConfig, InspectInfo, Issue, NormalizedSample, SourceDraft, TestResult } from '../types/setup';

const BASE = import.meta.env.VITE_API_URL || '';

async function request<T>(method: 'GET' | 'POST', path: string, body?: unknown): Promise<{ status: number; data: T }> {
  const r = await fetch(`${BASE}${path}`, {
    method,
    headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  let data: unknown = null;
  try { data = await r.json(); } catch { /* non-JSON error body */ }
  return { status: r.status, data: data as T };
}

export interface SaveResponse {
  saved: boolean;
  created?: boolean;
  duplicate_of?: string;
  revision?: number;
  active?: ActiveConfig;
  issues?: Issue[];
}

export const setupApi = {
  inspect: async (filename: string, content: string) => (await request<InspectInfo>('POST', '/api/setup/inspect', { filename, content })).data,
  test: async (draft: SourceDraft) => {
    const r = await request<TestResult>('POST', '/api/setup/test', draft);
    if (r.status >= 400 || !r.data) throw new Error(`Test failed (${r.status})`);
    return r.data;
  },
  save: (draft: SourceDraft) => request<SaveResponse>('POST', '/api/setup/config', draft),
  active: async () => {
    const r = await request<{ active: ActiveConfig | null }>('GET', '/api/setup/active');
    if (r.status >= 400) throw new Error(`Could not load the active configuration (${r.status})`);
    return r.data.active;
  },
  samples: async (limit: number) => {
    const r = await request<{ active_revision: number | null; source_mode: string | null; complete: boolean; total?: number; samples: NormalizedSample[] }>(
      'GET', `/api/setup/samples?limit=${limit}`);
    if (r.status >= 400) throw new Error(`Could not load samples (${r.status})`);
    return r.data;
  },
};
