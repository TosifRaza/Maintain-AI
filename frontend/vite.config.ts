import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'
import path from 'node:path'

// MAINTAIN AI frontend configuration (Stage 4).
// - Dev server binds to localhost only; the FastAPI backend is expected at
//   VITE_API_BASE_URL (default http://localhost:8000). No proxy is used:
//   the backend's ALLOWED_ORIGINS already permits http://localhost:5173.
// - Cross-origin requests go directly to the API; see docs and
//   reports/stage4_preflight_verification.md for the CORS clarification
//   (CORS is a browser policy, not authentication).
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, 'src'),
    },
  },
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
  },
  preview: {
    host: '127.0.0.1',
    port: 4173,
    strictPort: true,
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: path.resolve(__dirname, 'tests/setup.ts'),
    css: false,
    include: ['tests/unit/**/*.test.{ts,tsx}'],
    restoreMocks: true,
  },
})
