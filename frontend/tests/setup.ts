import '@testing-library/jest-dom/vitest'

/**
 * Global test setup (Vitest + jsdom).
 * Polyfills browser APIs jsdom does not implement; also resets fetch stubs
 * between tests. Fixtures are recorded LIVE responses used ONLY in these
 * isolated tests — they are never wired into production code paths.
 */

// ResizeObserver stub (Recharts ResponsiveContainer needs it)
class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}
if (typeof globalThis.ResizeObserver === 'undefined') {
  globalThis.ResizeObserver = ResizeObserverStub as unknown as typeof ResizeObserver
}

// matchMedia stub (reduced-motion checks)
if (typeof window !== 'undefined' && !window.matchMedia) {
  window.matchMedia = (query: string) =>
    ({
      matches: false,
      media: query,
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    }) as unknown as MediaQueryList
}

// URL.createObjectURL stub (CSV download tests)
if (typeof URL !== 'undefined' && typeof URL.createObjectURL !== 'function') {
  URL.createObjectURL = () => 'blob:stub'
  URL.revokeObjectURL = () => {}
}
