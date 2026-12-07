import { describe, expect, it } from 'vitest';
import { pointerToPixel, scaleBar, separation, toIsoInstant, verifiedScale } from './evidenceMarks';
import type { EvidenceObservation } from '../types/portal';

const obs = (kind: 'candidate_onset' | 'front_position', x: number, y: number): EvidenceObservation => ({
  id: 1, evidence_id: 'images/a.png', run_id: 'r', kind, status: 'operator_marked', data: { x_px: x, y_px: y, image_width_px: 640, image_height_px: 480 },
  note: null, assignment: null, created_utc: '', actor: null, reviewed_utc: null, reviewed_by: null, open_link: '',
});

describe('evidence marks', () => {
  it('maps a pointer to image pixels and ignores points outside the image', () => {
    const box = { left: 10, top: 20, width: 320, height: 240 };
    expect(pointerToPixel(170, 140, box, { width: 640, height: 480 })).toEqual({ x: 320, y: 240 });
    expect(pointerToPixel(5, 140, box, { width: 640, height: 480 })).toBeNull();
  });
  it('treats only a fully verified scale as usable', () => {
    expect(verifiedScale(null)).toBeNull();
    expect(verifiedScale({ um_per_px: 2, um_per_px_sigma: 0.1, reference: 'stage micrometer' })).not.toBeNull();
    expect(verifiedScale({ um_per_px: 2, um_per_px_sigma: 0.1, reference: '' })).toBeNull();
  });
  it('picks a round scale-bar length', () => {
    const b = scaleBar({ um_per_px: 2, um_per_px_sigma: 0.1, reference: 'r' }, 100);
    expect(b.um).toBe(200); expect(b.px).toBe(100); expect(b.label).toBe('200 µm');
  });
  it('gives a physical separation only with a verified scale', () => {
    const o = [obs('candidate_onset', 0, 0), obs('front_position', 30, 40)];
    expect(separation(o, null)).toEqual({ px: 50, physical: null });
    const s = separation(o, { um_per_px: 2, um_per_px_sigma: 0.1, reference: 'r' });
    expect(s?.physical).toEqual({ px: 50, um: 100, um_sigma: 5 });
    expect(separation([obs('candidate_onset', 0, 0)], null)).toBeNull();
  });
  it('builds an instant with an explicit zone, or none', () => {
    expect(toIsoInstant('2026-03-03T10:00', 'utc')).toBe('2026-03-03T10:00:00Z');
    expect(toIsoInstant('', 'utc')).toBeUndefined();
  });
});
