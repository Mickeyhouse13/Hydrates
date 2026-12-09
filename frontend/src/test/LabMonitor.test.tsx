import { describe, expect, it } from 'vitest';
import { linePath } from '../components/lab/chartMath';
import { readout, type LabHistory } from '../components/lab/data';

const history = (quality: string, value: number | null): LabHistory => ({
  now: 100, run: null, points: [],
  latest: { flow: { value, quality, collected_unix_s: 90 } },
  last_valid: { flow: { value: -0.064, collected_unix_s: 80 } },
});

describe('Lab Controller readouts', () => {
  it('keep signed readings and valid zeros', () => {
    expect(readout(history('ok', -0.064), 'flow').value).toBe(-0.064);
    expect(readout(history('ok', 0), 'flow')).toMatchObject({ value: 0, state: 'ok', note: null });
  });
  it('never show a stale or missing reading as current', () => {
    expect(readout(history('stale', 5), 'flow')).toMatchObject({ value: null, state: 'stale' });
    expect(readout(history('ok', 5), 'flow', true).value).toBeNull();
    expect(readout(history('missing', null), 'flow').note).toContain('last valid');
    expect(readout(null, 'flow').note).toContain('no valid reading');
  });
  it('leave a gap in the chart where readings are missing', () => {
    expect(linePath([1, null, 2, 3], (i) => i, (v) => v)).toBe('M0.0,1.0M2.0,2.0L3.0,3.0');
  });
});
