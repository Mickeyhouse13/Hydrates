/** Canvas heatmap of an axisymmetric (r,z) field, mirrored about the axis so the display shows
 * the full reactor cross-section like the paper's figures. Includes a colour bar. */
import { useEffect, useRef } from 'react';

interface Props {
  /** nr*nz values, index = j*nr + i, i = radial (0 on the axis), j = axial (0 at the top) */
  values: Float32Array;
  nr: number;
  nz: number;
  min: number;
  max: number;
  unit?: string;
  width?: number;
  height?: number;
  label: string;
}

/** Blue -> cyan -> green -> yellow -> red (jet-like, matching the paper's figures). */
export function colormap(t: number): [number, number, number] {
  const x = Math.min(Math.max(t, 0), 1);
  const r = Math.min(Math.max(1.5 - Math.abs(4 * x - 3), 0), 1);
  const g = Math.min(Math.max(1.5 - Math.abs(4 * x - 2), 0), 1);
  const b = Math.min(Math.max(1.5 - Math.abs(4 * x - 1), 0), 1);
  return [Math.round(r * 255), Math.round(g * 255), Math.round(b * 255)];
}

export function Heatmap({ values, nr, nz, min, max, unit, width = 300, height = 340, label }: Props) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const cv = ref.current;
    if (!cv) return;
    const ctx = cv.getContext('2d');
    if (!ctx || typeof ctx.createImageData !== 'function') return; // jsdom / no canvas support
    const W = 2 * nr;
    const img = ctx.createImageData(W, nz);
    for (let j = 0; j < nz; j++) {
      for (let c = 0; c < W; c++) {
        const i = c < nr ? nr - 1 - c : c - nr; // mirror about the axis
        const t = (values[j * nr + i] - min) / (max - min || 1);
        const [r, g, b] = colormap(t);
        const o = (j * W + c) * 4;
        img.data[o] = r; img.data[o + 1] = g; img.data[o + 2] = b; img.data[o + 3] = 255;
      }
    }
    const off = document.createElement('canvas');
    off.width = W; off.height = nz;
    off.getContext('2d')?.putImageData(img, 0, 0);
    ctx.imageSmoothingEnabled = true;
    ctx.clearRect(0, 0, cv.width, cv.height);
    ctx.drawImage(off, 0, 0, cv.width, cv.height);
  }, [values, nr, nz, min, max]);

  const stops = Array.from({ length: 11 }, (_, k) => {
    const [r, g, b] = colormap(k / 10);
    return `rgb(${r},${g},${b}) ${k * 10}%`;
  }).join(',');

  return (
    <div style={{ display: 'flex', gap: 10, alignItems: 'stretch' }}>
      <canvas ref={ref} width={width} height={height} role="img" aria-label={label}
        style={{ width, height, border: '1px solid #8886' }} />
      <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', fontSize: 11 }}>
        <span>{max.toPrecision(3)}</span>
        <div style={{ width: 14, flex: 1, background: `linear-gradient(to top,${stops})`, margin: '3px 0' }} />
        <span>{min.toPrecision(3)}</span>
        {unit && <span style={{ opacity: 0.7 }}>{unit}</span>}
      </div>
    </div>
  );
}
