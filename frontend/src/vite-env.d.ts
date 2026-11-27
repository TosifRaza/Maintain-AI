/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Base URL of the MAINTAIN AI FastAPI backend. */
  readonly VITE_API_BASE_URL?: string
  /** Per-request timeout in milliseconds. */
  readonly VITE_API_TIMEOUT_MS?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
