/** Request building and wording for the Run Analysis view. The numbers come from the server; nothing here fits anything. */
import type { FrontAnalysisInputs, FrontPhysical, FrontFit, FrontResult } from '../types/portal';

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

/** Whether the inputs on screen are exactly those of a saved analysis (the note does not change the result, so it is ignored). */
export function sameInputs(a: FrontAnalysisInputs, b: FrontAnalysisInputs): boolean {
  const sig = (i: FrontAnalysisInputs) => JSON.stringify([[...i.mark_ids].sort((x, y) => x - y), i.onset_mark_id ?? null,
    i.axis ? [i.axis.origin.x_px, i.axis.origin.y_px, i.axis.through.x_px, i.axis.through.y_px] : null,
    i.interval?.t_from_s ?? null, i.interval?.t_to_s ?? null, i.shared_reference]);
  return sig(a) === sig(b);
}

interface Pt { x: number; y: number }
export interface AxisTicks { unit: 'µm' | 'px'; from: Pt; to: Pt; normal: Pt; ticks: (Pt & { label: string })[] }

/** The capillary axis across a frame, with round ticks measured from its origin: µm with a verified scale, else pixels. */
export function axisTicks(axis: FrontResult['axis'], width: number, height: number, umPerPx: number | null): AxisTicks | null {
  const o = { x: axis.origin.x_px, y: axis.origin.y_px };
  // `direction` holds the second clicked point of an operator axis, and a unit vector for the default image x axis
  const d = axis.defined_by === 'operator_points' ? { x: axis.direction.x_px - o.x, y: axis.direction.y_px - o.y } : { x: axis.direction.x_px, y: axis.direction.y_px };
  const n = Math.hypot(d.x, d.y);
  if (!(n > 0)) return null;
  const u = { x: d.x / n, y: d.y / n };
  let lo = -Infinity, hi = Infinity;                                     // where the axis line crosses the frame edges
  for (const [p, v, lim] of [[o.x, u.x, width], [o.y, u.y, height]]) {
    if (Math.abs(v) < 1e-9) continue;
    const a = (0 - p) / v, b = (lim - p) / v;
    lo = Math.max(lo, Math.min(a, b)); hi = Math.min(hi, Math.max(a, b));
  }
  const scale = umPerPx ?? 1, span = (hi - lo) * scale;
  if (!(span > 0) || !Number.isFinite(span)) return null;
  const raw = span / 6, mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? 10 * mag;
  const at = (s: number): Pt => ({ x: o.x + u.x * s, y: o.y + u.y * s });
  const ticks: AxisTicks['ticks'] = [];
  for (let k = Math.ceil((lo * scale) / step); k * step <= hi * scale + 1e-9; k++) ticks.push({ ...at((k * step) / scale), label: String(Number((k * step).toPrecision(6))) });
  return { unit: umPerPx ? 'µm' : 'px', from: at(lo), to: at(hi), normal: { x: -u.y, y: u.x }, ticks };
}
