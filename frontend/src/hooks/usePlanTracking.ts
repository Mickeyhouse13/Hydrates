import { useCallback, useEffect, useState } from 'react';
import type { PlanTracking } from '../types/portal';
import { portalApi } from '../utils/portalApi';

/** The plan the operator tracks for this run (server-stored), or null. Reloaded on demand after start/stop. */
export function usePlanTracking(key: string | null) {
  const [state, setState] = useState<{ key: string | null; tracking: PlanTracking | null; error: string | null } | null>(null);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!key) return;
    let alive = true;
    void portalApi.planTracking(key).then((r) => { if (alive) setState({ key, tracking: r.ok ? r.data.tracking : null, error: r.ok ? null : r.error.error }); });
    return () => { alive = false; };
  }, [key, tick]);
  const reload = useCallback(() => setTick((n) => n + 1), []);
  const mine = state && state.key === key ? state : null;
  return { tracking: mine?.tracking ?? null, error: mine?.error ?? null, loaded: key === null || mine !== null, reload };
}
