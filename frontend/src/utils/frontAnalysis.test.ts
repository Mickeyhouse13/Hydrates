import { describe, expect, it } from 'vitest';
import { buildInputs, describeRate } from './frontAnalysis';

const base = { excluded: new Set<number>([2]), allMarkIds: [1, 2, 3], onsetId: null, axis: null, from: '', to: '', shared: true, note: ' n ' };

describe('buildInputs', () => {
  it('sends only the included marks and leaves an empty interval out', () => {
    const i = buildInputs(base);
    expect(i.mark_ids).toEqual([1, 3]); expect(i.interval).toBeNull(); expect(i.note).toBe('n');
  });
  it('sends typed interval bounds as numbers', () => {
    expect(buildInputs({ ...base, from: '2', to: '10.5' }).interval).toEqual({ t_from_s: 2, t_to_s: 10.5 });
    expect(buildInputs({ ...base, from: 'x' }).interval).toBeNull();
  });
});

describe('describeRate', () => {
  it('quotes µm/s with both uncertainty parts only when physical', () => {
    const r = describeRate({ available: true, v_px_s: 20, sigma_fit_px_s: 0.1 },
      { available: true, v_um_s: 50, sigma_total_um_s: 1.2, sigma_fit_um_s: 0.5, sigma_cal_um_s: 1, ci95_halfwidth_um_s: 3, um_per_px: 2.5, um_per_px_sigma: 0.05, calibration_reference: 'ref' });
    expect(r.physical).toBe(true); expect(r.headline).toBe('50.00 ± 1.20 µm/s'); expect(r.detail.join(' ')).toMatch(/calibration ±1.00/);
  });
  it('falls back to pixels and lists why', () => {
    const r = describeRate({ available: true, v_px_s: 20, sigma_fit_px_s: 0.1 }, { available: false, reasons: ['no scale'] });
    expect(r.physical).toBe(false); expect(r.headline).toContain('px/s'); expect(r.detail).toContain('no scale');
  });
  it('says so when there is no fit', () => {
    expect(describeRate({ available: false, reason: 'need 3' }, null).headline).toContain('need 3');
  });
});
