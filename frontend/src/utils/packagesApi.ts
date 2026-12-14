/** Reopen run packages read-only (backend/mh100_app/package_reopen.py). */
import type { PackageCheck, ReopenedPackage, ReopenedSummary, WorkspaceResult } from '../types/packages';

const BASE = (import.meta.env.VITE_API_URL || '') + '/api/packages';
type Result<T> = { ok: true; data: T } | { ok: false; error: string };

async function read<T>(r: Response): Promise<Result<T>> {
  let body: unknown = null;
  try { body = await r.json(); } catch { /* not JSON */ }
  if (!r.ok) return { ok: false, error: (body as { error?: string } | null)?.error ?? `${r.status} ${r.statusText}` };
  return { ok: true, data: body as T };
}

export const packagesApi = {
  reopen: async (file: File) => read<{ package: ReopenedPackage; duplicate: boolean; workspace?: WorkspaceResult | null }>(
    await fetch(`${BASE}/reopen?filename=${encodeURIComponent(file.name)}`, { method: 'POST', headers: { 'Content-Type': 'application/zip' }, body: file })),
  list: async () => read<{ packages: ReopenedSummary[] }>(await fetch(BASE)),
  get: async (id: string) => read<ReopenedPackage>(await fetch(`${BASE}/${encodeURIComponent(id)}`)),
  check: async (id: string) => read<PackageCheck>(await fetch(`${BASE}/${encodeURIComponent(id)}/check`)),
  fileUrl: (id: string, path: string) => `${BASE}/${encodeURIComponent(id)}/file?path=${encodeURIComponent(path)}`,
};
