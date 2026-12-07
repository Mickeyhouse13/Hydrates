/** Pure helpers for reviewing saved frames and spectra. Pixel coordinates are in the image's own pixel grid and are the only
 *  position stored; a physical length is derived only when the frame has a VERIFIED pixel scale (µm/px, its uncertainty and a
 *  calibration reference, all recorded by the server). */
import type { EvidenceCalibration, EvidenceObservation } from '../types/portal';

/** Image pixel under a pointer, from the on-screen box of the image and its natural size. null when the pointer is outside it. */
export function pointerToPixel(clientX: number, clientY: number, box: { left: number; top: number; width: number; height: number },
  natural: { width: number; height: number }): { x: number; y: number } | null {
  if (box.width <= 0 || box.height <= 0) return null;
  const fx = (clientX - box.left) / box.width, fy = (clientY - box.top) / box.height;
  if (fx < 0 || fx > 1 || fy < 0 || fy > 1) return null;
  return { x: Math.round(fx * natural.width * 100) / 100, y: Math.round(fy * natural.height * 100) / 100 };
}

/** A calibration is usable for distances only when the server marked it verified (all three fields). */
export function verifiedScale(cal: EvidenceCalibration | null | undefined): EvidenceCalibration | null {
  return cal && cal.um_per_px > 0 && Number.isFinite(cal.um_per_px) && cal.reference ? cal : null;
}

const NICE = [1, 2, 5];

/** A round scale-bar length (µm) whose pixel width is nearest `targetPx`. */
export function scaleBar(cal: EvidenceCalibration, targetPx: number): { um: number; px: number; label: string } {
  const rawUm = targetPx * cal.um_per_px;
  const mag = 10 ** Math.floor(Math.log10(rawUm));
  const um = [...NICE.map((n) => n * mag), 10 * mag].reduce((best, v) => (Math.abs(v - rawUm) < Math.abs(best - rawUm) ? v : best));
  return { um, px: um / cal.um_per_px, label: um >= 1000 ? `${um / 1000} mm` : `${um} µm` };
}

export interface Separation { px: number; um: number; um_sigma: number }

/** Distance between the latest candidate-onset and front-position marks on one frame. Scale uncertainty only (not a position error). */
export function separation(obs: EvidenceObservation[], cal: EvidenceCalibration | null): { px: number; physical: Separation | null } | null {
  const last = (k: string) => [...obs].reverse().find((o) => o.kind === k && o.data.x_px !== undefined);
  const a = last('candidate_onset'), b = last('front_position');
  if (!a || !b) return null;
  const px = Math.hypot((a.data.x_px as number) - (b.data.x_px as number), (a.data.y_px as number) - (b.data.y_px as number));
  const c = verifiedScale(cal);
  return { px, physical: c ? { px, um: px * c.um_per_px, um_sigma: px * c.um_per_px_sigma } : null };
}

/** Datetime-local text + zone choice -> ISO instant with an explicit offset. Nothing is assumed: no value, no timestamp. */
export function toIsoInstant(local: string, zone: 'utc' | 'local'): string | undefined {
  if (!local) return undefined;
  const text = local.length === 16 ? `${local}:00` : local;
  if (zone === 'utc') return `${text}Z`;
  const d = new Date(text);
  return Number.isNaN(d.getTime()) ? undefined : d.toISOString();
}

export async function fileToBase64(file: Blob): Promise<string> {
  const bytes = new Uint8Array(await file.arrayBuffer());
  let bin = '';
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(bin);
}

export const newRequestId = () => (globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(16).slice(2)}`);

/** Reference bands drawn only when the operator turns the overlay on (Chen, Pinho & Hartman 2017; 532 nm, 1800 gr/mm). */
export const REFERENCE_BANDS = [
  { cm1: 2904, label: 'hydrate large cavity 2904' }, { cm1: 2915, label: 'hydrate small cavity 2915' }, { cm1: 2916, label: 'CH₄ gas 2916' },
];
