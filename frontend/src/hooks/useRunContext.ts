/** The run context shared by Protocols & Run Control, Overview and P-T Trajectory.
 * Follows the active (not finished) run; when there is none it keeps showing the run the operator last focused,
 * so a finished run stays reachable from the pages it links to. */
import { useCallback, useEffect, useRef, useState } from 'react';
import { runApi } from '../utils/runControlApi';
import type { LabRun } from '../types/runControl';

const FOCUS_KEY = 'mh100.focusRun';

export interface RunContext {
  run: LabRun | null;
  loading: boolean;
  error: string | null;
  fetchedAtMs: number;
  /** Re-read the run from the server (called after every action and by the poll). */
  refresh: () => Promise<void>;
  /** Replace the cached run with a fresh server answer (from an action) and remember it as the focused run. */
  adopt: (run: LabRun) => void;
  focus: (runId: string | null) => void;
}

export function useRunContext(): RunContext {
  const [run, setRun] = useState<LabRun | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [fetchedAtMs, setFetchedAtMs] = useState(() => Date.now());
  const seq = useRef(0);

  const adopt = useCallback((r: LabRun) => {
    seq.current += 1;
    setRun(r); setFetchedAtMs(Date.now()); setError(null);
    try { sessionStorage.setItem(FOCUS_KEY, r.run_id); } catch { /* storage unavailable */ }
  }, []);

  const refresh = useCallback(async () => {
    const mine = ++seq.current;
    const active = await runApi.active();
    if (mine !== seq.current) return;
    if (active === 'error') { setError('Could not load the run context'); setLoading(false); return; }
    if (active) { adopt(active); setLoading(false); return; }
    let focusId: string | null = null;
    try { focusId = sessionStorage.getItem(FOCUS_KEY); } catch { /* ignore */ }
    if (focusId) {
      const r = await runApi.get(focusId);
      if (mine !== seq.current) return;
      if (r.ok) { setRun(r.run); setFetchedAtMs(Date.now()); setError(null); setLoading(false); return; }
    }
    setRun(null); setError(null); setLoading(false);
  }, [adopt]);

  const focus = useCallback((id: string | null) => {
    try { if (id) sessionStorage.setItem(FOCUS_KEY, id); else sessionStorage.removeItem(FOCUS_KEY); } catch { /* ignore */ }
  }, []);

  useEffect(() => {
    const first = setTimeout(() => void refresh(), 0);
    const id = setInterval(() => void refresh(), 3000);
    return () => { clearTimeout(first); clearInterval(id); };
  }, [refresh]);

  return { run, loading, error, fetchedAtMs, refresh, adopt, focus };
}
