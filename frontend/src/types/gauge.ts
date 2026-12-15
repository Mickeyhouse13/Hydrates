/** Reactor pressure read by eye from a gauge (backend/mh100_app/gauge.py). */
export interface Gauge {
  id: string; location: string; unit: string; range_max: number; division: number; accuracy: number | null;
  calibration_reference: string | null; calibrated_on: string | null; notes: string | null; reads_reactor: boolean;
  /** why its readings are kept for reference only; empty when they can count as measured reactor pressure */
  reference_only: string[];
}
export interface GaugeReading {
  id: number; utc: string; read_by: string | null; value: number; unit: string; bar_abs: number; uncertainty_bar: number;
  barometric_bar: number | null; barometric_assumed: boolean; gauge: Omit<Gauge, 'reference_only' | 'notes'>; withdrawn: string | null; reference_only: string[];
}
export interface GaugeState { readings: GaugeReading[]; due_utc: string | null; due_because: string | null; interval_s: number }
