/** The stage-marked record of a cooling-and-hold run; null for every other run. Re-read while the run is open. */
import { useCallback, useEffect, useState } from 'react';
import { portalApi } from '../utils/portalApi';
import type { PtStageRecord } from '../types/ptStages';

const POLL_MS = 5000;

export function usePtStages(key: string | null): { rec: PtStageRecord | null; reload: () => void } {
  const [got, setGot] = useState<{ key: string; rec: PtStageRecord | null } | null>(null);
  const [tick, setTick] = useState(0);
  const reload = useCallback(() => setTick((t) => t + 1), []);
  useEffect(() => {
    if (!key) return;
    let alive = true;
    void portalApi.ptStages(key).then((r) => {
      if (!alive || (!r.ok && r.status === 0)) return;                        // unreachable: keep what is shown
      setGot({ key, rec: r.ok && r.data?.available ? r.data : null });
    });
    return () => { alive = false; };
  }, [key, tick]);
  const rec = got && got.key === key ? got.rec : null;
  const live = rec?.live ?? false;
  useEffect(() => {
    if (!live) return;
    const id = setInterval(reload, POLL_MS);
    return () => clearInterval(id);
  }, [live, reload]);
  return { rec, reload };
}
