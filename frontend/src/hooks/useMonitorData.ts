/** The data a monitoring page shows, resolved from the URL's run and the shared sources.
 *
 * - A run that is open (not started / running / paused) and bound to the ACTIVE source reads the live normalized samples,
 *   filtered to the run's window when "Only this run's data" is on.
 * - A finished run is read from its own saved record
 *   (bound revision, recorded window, original timestamps) so it opens the same way whatever source is active now.
 * Nothing here writes anything. */
import { useCallback, useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import type { LabRun } from '../types/runControl';
import type { Annotation, MonitorSamples, PortalError } from '../types/portal';
import type { SourceData } from './useSourceData';
import { runApi } from '../utils/runControlApi';
import { portalApi } from '../utils/portalApi';
import { samplesInRunWindow } from '../utils/runWindow';
import { buildSearch, parseParams, pointsFromSamples, pointsFromTelemetry, type Basis, type MonPoint, type MonitorParams } from '../utils/monitor';

export type MonitorState = 'loading' | 'ready' | 'no-source' | 'no-eligible' | 'unavailable';

/** The Lab Controller's samples arrive, but none carries a rail temperature or upstream pressure (no verified source
 *  supplies them yet), so the T/P charts are empty for a different reason than "no samples". */
export const LAB_CONTROLLER_NO_TP = 'The Lab Controller supplies no rail temperature or upstream pressure, so these charts stay empty. '
  + 'Its readings are on Thermal & Pressure and Hydrodynamics.';

export interface MonitorData {
  run: LabRun | null;
  review: boolean;
  points: MonPoint[];
  basis: Basis;
  state: MonitorState;
  reason: string | null;
  sourceMode: string | null;
  pressureBasis: string | null;
  reduced: boolean;
  telemetry: MonitorSamples | null;
  annotations: Annotation[];
  reloadAnnotations: () => void;
  /** the key to address the run's saved record with (run id, or the experiment id of a legacy record) */
  key: string | null;
}

export function useMonitorParams(): [MonitorParams, (patch: Partial<MonitorParams>, replace?: boolean) => void] {
  const [sp, setSp] = useSearchParams();
  const params = useMemo(() => parseParams(sp), [sp]);
  const update = useCallback((patch: Partial<MonitorParams>, replace = true) => {
    setSp(buildSearch({ ...parseParams(sp), ...patch }).replace(/^\?/, ''), { replace });
  }, [sp, setSp]);
  return [params, update];
}

type Fetched<T> = { key: string; res: T } | null;

export function useMonitorData(source: SourceData, ctxRun: LabRun | null, params: MonitorParams): MonitorData {
  const wantId = params.run;
  const [fetchedRun, setFetchedRun] = useState<Fetched<LabRun | null>>(null);
  useEffect(() => {
    if (!wantId || ctxRun?.run_id === wantId) return;
    let alive = true;
    void runApi.get(wantId).then((r) => { if (alive) setFetchedRun({ key: wantId, res: r.ok ? r.run : null }); });
    return () => { alive = false; };
  }, [wantId, ctxRun?.run_id]);

  const external = !!wantId && ctxRun?.run_id !== wantId;
  const runPending = external && fetchedRun?.key !== wantId;
  const run: LabRun | null = external ? (fetchedRun?.key === wantId ? fetchedRun.res : null) : ctxRun;
  const finished = !!run && (run.status === 'ended' || run.status === 'interrupted');
  // a requested id that is not a lab run may still be a saved record (a legacy experiment): read it from the portal
  const legacyKey = external && !runPending && !run ? wantId : null;
  const reviewKey = run ? (finished ? run.run_id : null) : legacyKey;
  const review = reviewKey !== null;
  const fixed = !params.follow && params.from !== null && params.to !== null;

  const [saved, setSaved] = useState<Fetched<{ res: Awaited<ReturnType<typeof portalApi.monitorSamples>>; from: number | null; to: number | null }>>(null);
  useEffect(() => {
    if (!reviewKey) return;
    let alive = true;
    const from = fixed ? params.from : null, to = fixed ? params.to : null;
    void portalApi.monitorSamples(reviewKey, from, to).then((res) => { if (alive) setSaved({ key: reviewKey, res: { res, from, to } }); });
    return () => { alive = false; };
  }, [reviewKey, fixed, params.from, params.to]);

  const [anns, setAnns] = useState<Fetched<Annotation[]>>(null);
  const [annTick, setAnnTick] = useState(0);
  const annKey = run?.run_id ?? reviewKey ?? wantId;
  useEffect(() => {
    if (!annKey) return;
    let alive = true;
    void portalApi.record(annKey).then((r) => { if (alive) setAnns({ key: annKey, res: r.ok ? r.data.record.annotations : [] }); });
    return () => { alive = false; };
  }, [annKey, annTick, run?.status]);
  const reloadAnnotations = useCallback(() => setAnnTick((n) => n + 1), []);
  const annotations = anns && anns.key === annKey ? anns.res : [];

  const liveSamples = useMemo(
    () => (params.only && run?.started_utc ? samplesInRunWindow(source.samples, run) : source.samples),
    [params.only, run, source.samples]);
  const live = useMemo(() => pointsFromSamples(liveSamples, run), [liveSamples, run]);

  const common = { run, review, annotations, reloadAnnotations, key: reviewKey ?? run?.run_id ?? null };
  const none = { points: [] as MonPoint[], basis: 'elapsed' as Basis, sourceMode: null, pressureBasis: null, reduced: false, telemetry: null };

  if (runPending || (review && (!saved || saved.key !== reviewKey))) return { ...common, ...none, state: 'loading', reason: null };
  if (review && saved) {
    const r = saved.res.res;
    if (!r.ok) return { ...common, ...none, state: 'unavailable', reason: (r.error as PortalError).error };
    const t = r.data;
    if (!t.available) return { ...common, ...none, sourceMode: t.source_mode, state: 'unavailable', reason: t.reason };
    const { points, basis } = pointsFromTelemetry(t);
    return { ...common, points, basis, sourceMode: t.source_mode, pressureBasis: t.pressure_basis, reduced: t.reduced, telemetry: t,
      state: points.length ? 'ready' : 'no-eligible',
      reason: points.length ? null : t.source_mode === 'LAB_CONTROLLER' ? LAB_CONTROLLER_NO_TP : 'This run has no samples inside its recorded window.' };
  }
  if (external && !run) return { ...common, ...none, state: 'unavailable', reason: `No run or record "${wantId}" was found.` };
  if (!source.initialized) return { ...common, ...none, state: 'loading', reason: null };
  if (!source.active) return { ...common, ...none, state: 'no-source', reason: 'No source is active. Choose one in Instrument Setup.' };
  const pb = run?.source.pressure_basis ?? source.active.config.pressure_basis;
  return { ...common, points: live.points, basis: live.basis, sourceMode: source.mode, pressureBasis: pb, reduced: false, telemetry: null,
    state: live.points.length ? 'ready' : 'no-eligible',
    reason: live.points.length ? null : source.mode === 'LAB_CONTROLLER' ? LAB_CONTROLLER_NO_TP
      : run?.started_utc && params.only ? `No sample of source revision ${run.source.bound_revision} falls inside run ${run.run_id}'s window.` : 'No samples have arrived yet.' };
}
