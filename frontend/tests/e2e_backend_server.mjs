/**
 * Cross-platform web-server helper for the Playwright T09 suite (Stage 5).
 *
 * Replaces the Stage 4 Bash-specific command (`bash -c "rm -f ... && python
 * -m uvicorn ..."`) with portable Node.js tooling so the E2E suite runs on
 * Windows, macOS and Linux alike (Stage 5 bug fix, section 3):
 * - deletes the dedicated temporary E2E database (never the developer's
 *   runtime database) with fs.rmSync — no `rm` shell command;
 * - spawns the REAL FastAPI backend (uvicorn) as a child process with the
 *   temporary DB_PATH env var;
 * - forwards stdout/stderr and exits when Playwright kills the process.
 *
 * Usage: node tests/e2e_backend_server.mjs [repoRoot]
 */
import { spawn } from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const frontendDir = path.dirname(fileURLToPath(import.meta.url)) // frontend/tests
const repoRoot = path.resolve(frontendDir, '..', '..')

const DB_RELATIVE = path.join('data', 'runtime', 'e2e_t09.db')
const dbPath = path.join(repoRoot, DB_RELATIVE)

// 1. Deterministic start: remove the temporary DB and any SQLite sidecars.
for (const suffix of ['', '-wal', '-shm', '-journal']) {
  const candidate = dbPath + suffix
  try {
    if (fs.existsSync(candidate)) fs.rmSync(candidate, { force: true })
  } catch (error) {
    console.error(`[e2e] could not remove ${candidate}:`, error)
    process.exit(1)
  }
}

// 2. Spawn the backend with the isolated database.
const isWindows = process.platform === 'win32'
const pythonExecutable = isWindows ? 'python' : 'python3'
const command = isWindows ? pythonExecutable : pythonExecutable
const args = [
  '-m', 'uvicorn', 'backend.app.main:create_app', '--factory',
  '--host', '127.0.0.1', '--port', '8000',
]

const child = spawn(command, args, {
  cwd: repoRoot,
  env: {
    ...process.env,
    DB_PATH: path.join('data', 'runtime', 'e2e_t09.db'),
    APP_HOST: '127.0.0.1',
    APP_PORT: '8000',
    MPLBACKEND: 'Agg',
  },
  stdio: 'inherit',
  shell: isWindows, // npm-style .cmd resolution only where needed
})

console.log(`[e2e] backend starting (pid ${child.pid}), DB: ${DB_RELATIVE} (fresh)`)

// Forward termination: Playwright kills the process tree; also handle direct
// signals for manual runs.
function shutdown() {
  if (!child.killed) {
    try {
      child.kill(isWindows ? undefined : 'SIGTERM')
    } catch {
      /* already gone */
    }
  }
  process.exit(0)
}
process.on('SIGINT', shutdown)
process.on('SIGTERM', shutdown)

child.on('exit', (code) => {
  process.exit(code ?? 0)
})
