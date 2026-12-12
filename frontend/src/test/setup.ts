import '@testing-library/jest-dom/vitest';

// Provide a minimal CSS.supports for Mantine
if (typeof CSS === 'undefined') {
  (globalThis as any).CSS = { supports: () => false };
}

// Provide a ResizeObserver stub for Mantine components that observe size
// (Textarea autosize, charts, etc.) — jsdom has no native implementation.
if (typeof (globalThis as any).ResizeObserver === 'undefined') {
  (globalThis as any).ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
}

// Provide document.fonts (FontFaceSet) for Mantine's autosize Textarea, which listens
// for font-loading completion to recompute height — jsdom has no FontFaceSet.
if (typeof document.fonts === 'undefined') {
  Object.defineProperty(document, 'fonts', {
    value: { addEventListener: () => {}, removeEventListener: () => {} },
    configurable: true,
  });
}

// Provide a minimal 2D canvas context for uPlot (TimeChart) — jsdom does not
// implement HTMLCanvasElement.getContext, which otherwise throws asynchronously
// during uPlot's render loop after a chart-bearing page mounts.
if (typeof HTMLCanvasElement !== 'undefined') {
  (HTMLCanvasElement.prototype as any).getContext = () => ({
    clearRect: () => {}, fillRect: () => {}, strokeRect: () => {},
    beginPath: () => {}, closePath: () => {}, moveTo: () => {}, lineTo: () => {},
    stroke: () => {}, fill: () => {}, arc: () => {}, save: () => {}, restore: () => {},
    translate: () => {}, rotate: () => {}, scale: () => {}, rect: () => {}, clip: () => {},
    measureText: () => ({ width: 0 }), fillText: () => {}, strokeText: () => {}, setLineDash: () => {}, createLinearGradient: () => ({ addColorStop: () => {} }),
  });
}

// Provide window.matchMedia for Mantine color scheme
Object.defineProperty(window, 'matchMedia', {
  writable: true,
  value: (query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => false,
  }),
});

// uPlot draws series with Path2D, which jsdom does not provide.
if (typeof (globalThis as any).Path2D === 'undefined') {
  (globalThis as any).Path2D = class { moveTo() {} lineTo() {} rect() {} arc() {} closePath() {} bezierCurveTo() {} addPath() {} };
}
