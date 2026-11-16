import '@testing-library/jest-dom';

// Provide a minimal CSS.supports for Mantine
if (typeof CSS === 'undefined') {
  (globalThis as any).CSS = { supports: () => false };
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
