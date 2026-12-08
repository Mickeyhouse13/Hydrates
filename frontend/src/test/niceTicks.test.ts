import { describe, it, expect } from 'vitest';
import { niceTicks } from '../utils/chartTicks';

describe('niceTicks', () => {
  it('gives ordinary ticks for an ordinary range', () => {
    expect(niceTicks(0, 10)).toEqual([0, 2, 4, 6, 8, 10]);
  });
  it('never loops without bound for a non-finite or degenerate range', () => {
    expect(niceTicks(0, Infinity)).toEqual([]);
    expect(niceTicks(-Infinity, 5)).toEqual([]);
    expect(niceTicks(NaN, 5)).toEqual([]);
    expect(niceTicks(1, 1).length).toBeLessThanOrEqual(200);
    expect(niceTicks(0, 1e300).length).toBeLessThanOrEqual(200);
  });
});
