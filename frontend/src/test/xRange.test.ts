import { describe, it, expect } from 'vitest';
import { safeXRange } from '../components/monitor/xRange';

describe('safeXRange', () => {
  it('keeps a normal range as it is', () => {
    expect(safeXRange(0, 120)).toEqual([0, 120]);
    expect(safeXRange(1_797_000_000, 1_797_000_600)).toEqual([1_797_000_000, 1_797_000_600]);
  });

  it('widens a zero-width range, so the chart can step its ticks (one sample, or a zero-width selection)', () => {
    const [a, b] = safeXRange(1_797_000_000, 1_797_000_000);
    expect(b - a).toBeGreaterThanOrEqual(1);
    expect(a + (b - a) / 10).toBeGreaterThan(a);                // a tenth of the range is still above float resolution
    expect(safeXRange(0, 0)).toEqual([-0.5, 0.5]);
  });

  it('swaps a reversed range and replaces values that are not numbers', () => {
    expect(safeXRange(10, 0)).toEqual([0, 10]);
    expect(safeXRange(Number.NaN, 5)).toEqual([4.5, 5.5]);
    expect(safeXRange(null, undefined)).toEqual([-0.5, 0.5]);
  });
});
