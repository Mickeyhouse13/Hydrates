/** Measured Raman band quantities (backend/mh100_app/raman_peaks.py) and how the tracking plot reads each one. */

interface Band { position_cm1: number | null; snr: number | null; found: boolean; spike?: boolean; area?: number | null }
export interface Peaks {
  oh: { measured: boolean; bonded_ratio?: number | null; bonded_peak_cm1?: number | null; reason?: string };
  co2: { measured: boolean; found?: boolean; lower?: Band; upper?: Band; split_cm1?: number | null; reason?: string };
  ch4: { measured: boolean; band?: Band | null; classification?: string; reason?: string };
  error?: string;
}

export type MetricKey = 'oh' | 'co2split' | 'co2upper' | 'ch4';
export const METRICS: Record<MetricKey, { label: string; unit: string; get: (p: Peaks) => number | null; note: string }> = {
  oh: { label: 'O–H ratio I(3150)/I(3400)', unit: '', get: (p) => (p.oh?.measured ? p.oh.bonded_ratio ?? null : null),
    note: 'Liquid water is below 1. Ice and hydrate lattice water add a band near 3150 cm⁻¹, so the ratio jumps when either forms.' },
  co2split: { label: 'CO₂ doublet split', unit: 'cm⁻¹', get: (p) => (p.co2?.found ? p.co2.split_cm1 ?? null : null),
    note: 'Gas CO₂ sits near 1285 / 1388 cm⁻¹ (split ≈ 103). Dissolved and hydrate CO₂ both sit near 1275 / 1381, so position alone does not separate them.' },
  co2upper: { label: 'CO₂ upper band position', unit: 'cm⁻¹', get: (p) => (p.co2?.found ? p.co2.upper?.position_cm1 ?? null : null),
    note: 'Gas ≈ 1388 cm⁻¹; dissolved or hydrate ≈ 1381 cm⁻¹.' },
  ch4: { label: 'CH₄ C–H band position', unit: 'cm⁻¹', get: (p) => (p.ch4?.band?.found ? p.ch4.band.position_cm1 ?? null : null),
    note: 'Hydrate large cage 2904, small cage 2915, gas 2916 cm⁻¹ (Chen, Pinho & Hartman 2017). Only the 2904 band separates hydrate from gas.' },
};

export const fmt = (v: number | null | undefined, d = 2) => (v === null || v === undefined ? '—' : v.toFixed(d).replace('-', '−'));
