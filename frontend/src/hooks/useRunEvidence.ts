/** Saved evidence of ONE run (frames, spectra, observations), read from the portal. Never contacts an instrument. */
import { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { portalApi } from '../utils/portalApi';
import type { PortalEvidence, PortalRow } from '../types/portal';

type Loaded = { key: string; items: PortalEvidence[] } | { key: string; error: string };

export function useRunEvidence(runKey: string | null) {
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!runKey) return;
    let alive = true;
    void portalApi.evidence(runKey).then((r) => { if (alive) setLoaded(r.ok ? { key: runKey, items: r.data.evidence } : { key: runKey, error: r.error.error }); });
    return () => { alive = false; };
  }, [runKey, tick]);
  const reload = useCallback(() => setTick((t) => t + 1), []);
  const mine = loaded && loaded.key === runKey ? loaded : null;
  return { items: mine && 'items' in mine ? mine.items : null, error: mine && 'error' in mine ? mine.error : null, loading: !!runKey && !mine, reload };
}

/** The run being reviewed: the `?run=` address (so a link reopens the same run), chosen from the portal's saved records. */
export function useEvidenceRunChoice() {
  const [sp, setSp] = useSearchParams();
  const [rows, setRows] = useState<PortalRow[] | null>(null);
  useEffect(() => {
    let alive = true;
    void portalApi.list().then((r) => { if (alive && r.ok) setRows(r.data.runs); });
    return () => { alive = false; };
  }, []);
  const runKey = sp.get('run');
  const item = sp.get('item') ?? sp.get('frame') ?? sp.get('spectrum');
  const setRun = useCallback((key: string | null) => {
    const p = new URLSearchParams(sp);
    if (key) p.set('run', key); else p.delete('run');
    p.delete('item'); p.delete('frame'); p.delete('spectrum');
    setSp(p, { replace: true });
  }, [sp, setSp]);
  const setItem = useCallback((id: string | null) => {
    const p = new URLSearchParams(sp);
    p.delete('frame'); p.delete('spectrum');
    if (id) p.set('item', id); else p.delete('item');
    setSp(p, { replace: true });
  }, [sp, setSp]);
  return { runKey, rows, setRun, item, setItem };
}

/** What the run's own chart axis is (decides how an alignment is asked for). */
export function useRunTimeBasis(runKey: string | null) {
  const [basis, setBasis] = useState<{ key: string; kind: 'elapsed' | 'source_timestamp' | 'unknown' | null } | null>(null);
  useEffect(() => {
    if (!runKey) return;
    let alive = true;
    void portalApi.telemetry(runKey, 0, 1).then((r) => { if (alive) setBasis({ key: runKey, kind: r.ok && r.data.available ? r.data.time_basis.kind : null }); });
    return () => { alive = false; };
  }, [runKey]);
  return basis && basis.key === runKey ? basis.kind : undefined;     // undefined = still loading, null = no samples
}

export interface SpectrumData { x: number[]; y: number[]; baseline?: number[]; raw?: number[] }

/** A saved spectrum (raw: wavenumber_cm1,intensity; processed: wavenumber_cm1,intensity_processed,baseline,intensity_raw). */
export function useSpectrumFile(runKey: string | null, file: string | null) {
  const [loaded, setLoaded] = useState<{ id: string; data: SpectrumData | null } | null>(null);
  const id = runKey && file ? `${runKey}|${file}` : null;
  useEffect(() => {
    if (!runKey || !file || !id) return;
    let alive = true;
    void (async () => {
      try {
        const r = await fetch(portalApi.evidenceUrl(runKey, file));
        if (!r.ok) throw new Error(String(r.status));
        const rows = (await r.text()).split(/\r?\n/).slice(1).map((l) => l.split(',').map(Number)).filter((c) => c.length >= 2 && c.every(Number.isFinite));
        if (alive) setLoaded({ id, data: { x: rows.map((c) => c[0]), y: rows.map((c) => c[1]), baseline: rows[0]?.length >= 4 ? rows.map((c) => c[2]) : undefined, raw: rows[0]?.length >= 4 ? rows.map((c) => c[3]) : undefined } });
      } catch { if (alive) setLoaded({ id, data: null }); }
    })();
    return () => { alive = false; };
  }, [runKey, file, id]);
  return { loading: !!id && loaded?.id !== id, data: loaded && loaded.id === id ? loaded.data : null };
}
