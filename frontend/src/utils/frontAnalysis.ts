/** Request building and wording for the Run Analysis view. The numbers come from the server; nothing here fits anything. */
import type { FrontAnalysisInputs, FrontPhysical, FrontFit } from '../types/portal';

export interface AnalysisForm {
  excluded: ReadonlySet<number>;
  allMarkIds: number[];
  onsetId: number | null;
  axis: { origin: { x_px: number; y_px: number }; through: { x_px: number; y_px: number } } | null;
  from: string;
  to: string;
  shared: boolean;
  note: string;
}

export function buildInputs(f: AnalysisForm): FrontAnalysisInputs {
  const interval: { t_from_s?: number; t_to_s?: number } = {};
  if (f.from.trim() !== '' && Number.isFinite(Number(f.from))) interval.t_from_s = Number(f.from);
  if (f.to.trim() !== '' && Number.isFinite(Number(f.to))) interval.t_to_s = Number(f.to);
  return { mark_ids: f.allMarkIds.filter((id) => !f.excluded.has(id)), onset_mark_id: f.onsetId, axis: f.axis,
    interval: Object.keys(interval).length ? interval : null, shared_reference: f.shared, note: f.note.trim() || null };
}

/** The headline rate: physical (µm/s with its uncertainty parts) only when the server allowed it, else pixels with the reasons. */
export function describeRate(fit: FrontFit | null, phys: FrontPhysical | null): { headline: string; detail: string[]; physical: boolean } {
  if (!fit || !fit.available) return { headline: 'No rate: ' + (fit?.reason ?? 'not enough data'), detail: [], physical: false };
  if (phys?.available && phys.v_um_s !== undefined) {
    return { physical: true, headline: `${phys.v_um_s.toFixed(2)} ± ${phys.sigma_total_um_s?.toFixed(2)} µm/s`, detail: [
      `fit scatter ±${phys.sigma_fit_um_s?.toFixed(2)} µm/s`, `pixel-scale calibration ±${phys.sigma_cal_um_s?.toFixed(2)} µm/s (${phys.um_per_px} ± ${phys.um_per_px_sigma} µm/px, ${phys.calibration_reference})`,
      `95 % interval ±${phys.ci95_halfwidth_um_s?.toFixed(2)} µm/s`] };
  }
  return { physical: false, headline: `${fit.v_px_s?.toFixed(3)} ± ${fit.sigma_fit_px_s?.toFixed(3)} px/s (pixels only)`,
    detail: ['Physical rate unavailable:', ...(phys?.reasons ?? [])] };
}
