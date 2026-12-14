/** Experimental Portal API client (read-only review plus annotations). Never calls an instrument endpoint. */
import type { RunCoverage, FigureEvents, FigureProvenance, CohortSummary, HeatRelease, Nucleation, ThermalCombined, ThermalIdentification } from '../types/portal';
import type { Eligibility } from '../types/eligibility';
import type { EquilibriumCurve, PtStages } from '../types/ptStages';
import type { PlanTracking, PortalRecord, PortalRow, PortalTelemetry, PortalEvidence, TimelineItem, PortalError, Annotation, MonitorSamples, MonitorSelection,
  EvidenceObservation, FrontResult, FrontCompare, FrontCompareQuery, FrontAnalysisInputs, SavedFrontAnalysis, EvidenceFormats, RamanPreview, ProcessingParams, ProcessingResult, ObservationKind, ReactorMapRecord, ReactorLocation, KineticsFit, FigureSpec, RenderedFigure, SavedFigure, ResidenceEstimate } from '../types/portal';

const BASE = import.meta.env.VITE_API_URL || '';

export type Result<T> = { ok: true; data: T } | { ok: false; status: number; error: PortalError };

async function call<T>(method: 'GET' | 'POST' | 'DELETE', path: string, body?: unknown): Promise<Result<T>> {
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

function compareQs(q: FrontCompareQuery): string {
  const p = new URLSearchParams({ subcooling_basis: q.basis });
  if (q.source) p.set('source', q.source);
  for (const [k, v] of [['water_min', q.waterMin], ['water_max', q.waterMax], ['methane_min', q.methaneMin], ['methane_max', q.methaneMax]]) if (v.trim() !== '') p.set(k, v.trim());
  return `?${p.toString()}`;
}

export interface TeLogRow {
  t_s: number | null; frame_wall_unix_s: number | null; receipt_unix_s: number | null; source_unix_s: number | null;
  source_time_text?: string | null; control_temperature_c: number; setpoint_c: number; quality: string | null; source: string | null;
}
export interface TeLogGap { t_s: number | null; receipt_unix_s: number | null; note: string | null }
export interface TemperatureLog { run_id: string | null; experiment_id: string; n_rows: number; rows: TeLogRow[]; gaps?: TeLogGap[]; note: string }

export const portalApi = {
  list: (p: { q?: string; source?: string; status?: string; study?: string; review?: string; capillary?: string; coating?: string; cycle?: string; eligibility?: string } = {}) => {
    const qs = new URLSearchParams(Object.entries(p).filter(([, v]) => v) as [string, string][]).toString();
    return call<{ runs: PortalRow[]; total: number; summary?: CohortSummary }>('GET', `/runs${qs ? `?${qs}` : ''}`);
  },
  record: (key: string) => call<{ record: PortalRecord }>('GET', `/runs/${encodeURIComponent(key)}`),
  telemetry: (key: string, offset = 0, limit = 500) => call<PortalTelemetry>('GET', `/runs/${encodeURIComponent(key)}/telemetry?offset=${offset}&limit=${limit}`),
  ptStages: (key: string) => call<PtStages>('GET', `/runs/${encodeURIComponent(key)}/pt-stages`),
  equilibrium: (gas: string) => call<EquilibriumCurve>('GET', `/equilibrium?gas=${encodeURIComponent(gas)}`),
  coverage: (key: string) => call<RunCoverage>('GET', `/runs/${encodeURIComponent(key)}/coverage`),
  thermalId: (key: string) => call<ThermalIdentification>('GET', `/runs/${encodeURIComponent(key)}/thermal-identification`),
  thermalCombined: (includeSimulated: boolean) => call<ThermalCombined>('GET', `/thermal-identification?include_simulated=${includeSimulated}`),
  nucleation: (key: string) => call<Nucleation>('GET', `/runs/${encodeURIComponent(key)}/nucleation`),
  heatRelease: (key: string) => call<HeatRelease>('GET', `/runs/${encodeURIComponent(key)}/heat-release`),
  temperatureLog: (key: string) => call<TemperatureLog>('GET', `/runs/${encodeURIComponent(key)}/temperature-log`),
  evidence: (key: string) => call<{ evidence: PortalEvidence[] }>('GET', `/runs/${encodeURIComponent(key)}/evidence`),
  timeline: (key: string) => call<{ timeline: TimelineItem[] }>('GET', `/runs/${encodeURIComponent(key)}/timeline`),
  addNote: (key: string, text: string, request_id: string) =>
    call<{ annotation: Annotation; record: PortalRecord; duplicate: boolean }>('POST', `/runs/${encodeURIComponent(key)}/notes`, { text, request_id }),
  addFlag: (key: string, text: string, request_id: string, flag_type = 'missing_evidence') =>
    call<{ annotation: Annotation; record: PortalRecord; duplicate: boolean }>('POST', `/runs/${encodeURIComponent(key)}/flags`, { text, flag_type, request_id }),
  resolveFlag: (key: string, id: number) =>
    call<{ annotation: Annotation; record: PortalRecord }>('POST', `/runs/${encodeURIComponent(key)}/flags/${id}/resolve`),
  monitorSamples: (key: string, from?: number | null, to?: number | null) => {
    const q = new URLSearchParams();
    if (from != null) q.set('from', String(from));
    if (to != null) q.set('to', String(to));
    const qs = q.toString();
    return call<MonitorSamples>('GET', `/runs/${encodeURIComponent(key)}/monitor-samples${qs ? `?${qs}` : ''}`);
  },
  addMonitoringNote: (key: string, body: { text: string; request_id: string; chart: MonitorSelection['chart']; channel: MonitorSelection['channel'];
    time_basis: 'elapsed' | 'timestamp'; x_from: number; x_to: number; source_revision?: number | null }) =>
    call<{ annotation: Annotation; record: PortalRecord; duplicate: boolean }>('POST', `/runs/${encodeURIComponent(key)}/monitoring-annotations`, body),
  planTracking: (key: string) => call<{ tracking: PlanTracking | null; history: PlanTracking[] }>('GET', `/runs/${encodeURIComponent(key)}/plan-tracking`),
  startPlanTracking: (key: string, body: { request_id: string; plan: unknown[]; plan_name?: string; tol_t: number; tol_p: number;
    time_basis: 'elapsed' | 'timestamp'; origin_x?: number; source_revision?: number | null }) =>
    call<{ tracking: PlanTracking; duplicate: boolean; history: PlanTracking[] }>('POST', `/runs/${encodeURIComponent(key)}/plan-tracking`, body),
  stopPlanTracking: (key: string) => call<{ tracking: PlanTracking | null; history: PlanTracking[] }>('DELETE', `/runs/${encodeURIComponent(key)}/plan-tracking`),
  reactorMap: (key: string) => call<ReactorMapRecord>('GET', `/runs/${encodeURIComponent(key)}/reactor-map`),
  addLocation: (key: string, body: Record<string, unknown>) => call<{ location: ReactorLocation; duplicate: boolean }>('POST', `/runs/${encodeURIComponent(key)}/reactor-map/locations`, body),
  kineticsFits: (key: string) => call<{ fits: KineticsFit[] }>('GET', `/runs/${encodeURIComponent(key)}/kinetics-fits`),
  computeKineticsFit: (key: string, body: Record<string, unknown>) => call<{ fit: KineticsFit }>('POST', `/runs/${encodeURIComponent(key)}/kinetics-fits/compute`, body),
  saveKineticsFit: (key: string, body: Record<string, unknown>) => call<{ fit: KineticsFit; duplicate: boolean }>('POST', `/runs/${encodeURIComponent(key)}/kinetics-fits`, body),
  figureFields: () => call<{ fields: { field: string; label: string; unit: string; lab_controller?: boolean; analysis?: boolean }[] }>('GET', '/figure-fields'),
  figureEvents: (runs: string[]) => call<FigureEvents>('GET', `/figure-events?runs=${encodeURIComponent(runs.join(','))}`),
  figureBundleUrl: (key: string, id: number) => `${BASE}/api/portal/runs/${encodeURIComponent(key)}/figures/${id}/bundle.zip`,
  previewFigure: (key: string, spec: FigureSpec) => call<{ figure: RenderedFigure; provenance?: FigureProvenance }>('POST', `/runs/${encodeURIComponent(key)}/figures/preview`, { spec }),
  saveFigure: (key: string, spec: FigureSpec, request_id: string) => call<{ figure: SavedFigure; duplicate: boolean }>('POST', `/runs/${encodeURIComponent(key)}/figures`, { spec, request_id }),
  figures: (key: string) => call<{ figures: SavedFigure[] }>('GET', `/runs/${encodeURIComponent(key)}/figures`),
  reopenFigure: (key: string, id: number) => call<{ figure: SavedFigure; rendered: RenderedFigure | null; matches_saved?: boolean; provenance_recorded?: boolean; changes?: string[]; error?: string }>('GET', `/runs/${encodeURIComponent(key)}/figures/${id}`),
  figureDataUrl: (key: string, id: number) => `${BASE}/api/portal/runs/${encodeURIComponent(key)}/figures/${id}/data.csv`,
  eligibility: (key: string) => call<Eligibility>('GET', `/runs/${encodeURIComponent(key)}/eligibility`),
  residenceEstimates: (key: string) => call<{ estimates: ResidenceEstimate[] }>('GET', `/runs/${encodeURIComponent(key)}/residence-estimates`),
  addResidenceEstimate: (key: string, body: Record<string, unknown>) =>
    call<{ estimate: ResidenceEstimate; duplicate: boolean }>('POST', `/runs/${encodeURIComponent(key)}/residence-estimates`, body),
  evidenceFormats: () => call<EvidenceFormats>('GET', '/evidence/formats'),
  importFrame: (key: string, body: { request_id: string; filename: string; content_base64: string; source?: 'file_import' | 'preview_frame';
    source_note?: string; acquired_utc?: string; alignment?: { offset_s: number; original_timestamp_utc?: string };
    calibration?: { um_per_px: number; um_per_px_sigma: number; reference: string } }) =>
    call<{ evidence: PortalEvidence; duplicate: boolean }>('POST', `/runs/${encodeURIComponent(key)}/evidence/frames`, body),
  previewRaman: (key: string, body: { filename: string; content_base64: string }) =>
    call<{ preview: RamanPreview }>('POST', `/runs/${encodeURIComponent(key)}/evidence/raman/preview`, body),
  importRaman: (key: string, body: { request_id: string; filename: string; content_base64: string; acquired_utc?: string; sample_location?: string;
    assume_cm1?: boolean; alignment?: { offset_s: number; original_timestamp_utc?: string } }) =>
    call<{ evidence: PortalEvidence; duplicate: boolean }>('POST', `/runs/${encodeURIComponent(key)}/evidence/raman`, body),
  processRaman: (key: string, body: { evidence_id: string; processing: ProcessingParams; save?: boolean; request_id?: string }) =>
    call<ProcessingResult & { evidence?: PortalEvidence }>('POST', `/runs/${encodeURIComponent(key)}/evidence/raman/process`, body),
  observations: (key: string) => call<{ observations: EvidenceObservation[] }>('GET', `/runs/${encodeURIComponent(key)}/observations`),
  addObservation: (key: string, body: { request_id: string; evidence_id: string; kind: ObservationKind; x_px?: number; y_px?: number;
    position_cm1?: number; intensity?: number; view?: 'raw' | 'processed'; origin?: 'manual' | 'algorithm_suggestion'; processing_file?: string; note?: string;
    regime?: string; t_from_s?: number; t_to_s?: number; model_prediction?: { regime: string; basis: string } }) =>
    call<{ observation: EvidenceObservation; duplicate: boolean; chart_link: string | null }>('POST', `/runs/${encodeURIComponent(key)}/observations`, body),
  reviewObservation: (key: string, id: number, body: { status: 'confirmed' | 'rejected'; assignment?: string }) =>
    call<{ observation: EvidenceObservation }>('POST', `/runs/${encodeURIComponent(key)}/observations/${id}/review`, body),
  computeFront: (key: string, body: Omit<FrontAnalysisInputs, 'note'>) =>
    call<{ result: FrontResult }>('POST', `/runs/${encodeURIComponent(key)}/front-analyses/compute`, body),
  saveFront: (key: string, body: FrontAnalysisInputs & { request_id: string }) =>
    call<{ analysis: SavedFrontAnalysis; duplicate: boolean }>('POST', `/runs/${encodeURIComponent(key)}/front-analyses`, body),
  frontAnalyses: (key: string) => call<{ analyses: SavedFrontAnalysis[] }>('GET', `/runs/${encodeURIComponent(key)}/front-analyses`),
  frontCompare: (q: FrontCompareQuery) => call<FrontCompare>('GET', `/front-analyses/compare${compareQs(q)}`),
  frontCompareCsvUrl: (q: FrontCompareQuery) => `${BASE}/api/portal/front-analyses/compare.csv${compareQs(q)}`,
  evidenceUrl: (key: string, path: string) => `${BASE}/api/portal/runs/${encodeURIComponent(key)}/evidence/file?path=${encodeURIComponent(path)}`,
  packageUrl: (key: string) => `${BASE}/api/portal/runs/${encodeURIComponent(key)}/package`,
};
