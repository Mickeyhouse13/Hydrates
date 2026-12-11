/** A range uPlot can draw ticks for. uPlot steps from min to max by an increment derived from the range: with a zero-width
 *  range (one sample, or a zero-width selection) that increment is so small that min + incr == min, and its tick loop never
 *  ends ("RangeError: Invalid array length"). Widen such a range around its value; swap a reversed one. */
export function safeXRange(a: number | null | undefined, b: number | null | undefined): [number, number] {
  const lo = Number.isFinite(a) ? (a as number) : Number.isFinite(b) ? (b as number) : 0;
  const hi = Number.isFinite(b) ? (b as number) : lo;
  const [x0, x1] = lo <= hi ? [lo, hi] : [hi, lo];
  const pad = Math.max(Math.abs(x0) * 1e-9, 0.5);              // half a second either side; never below float resolution
  return x1 - x0 < pad ? [x0 - pad, x1 + pad] : [x0, x1];
}
