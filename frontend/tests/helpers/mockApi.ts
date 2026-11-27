/**
 * Shared fetch stubbing helper for isolated unit tests.
 *
 * IMPORTANT: this is a test-only tool. Mocked fixtures are recorded LIVE
 * backend responses (tests/fixtures/*.live.json) plus synthetic error
 * bodies; they exist to test UI behaviour in isolation and are NEVER wired
 * into the production fallback path (the app has no fabricated fallback).
 */
import fs from 'node:fs'
import path from 'node:path'
import { vi } from 'vitest'

const FIXTURE_DIR = path.resolve(__dirname, '../fixtures')

export function loadFixture(name: string): string {
  return fs.readFileSync(path.join(FIXTURE_DIR, name), 'utf-8')
}

export function loadFixtureJson<T>(name: string): T {
  return JSON.parse(loadFixture(name)) as T
}

export interface FetchCall {
  url: string
  method: string
  body?: unknown
}

export interface RouteResult {
  status?: number
  body: string
  contentType?: string
  headers?: Record<string, string>
}

export type RouteHandler = (call: FetchCall) => Promise<RouteResult | Response> | RouteResult | Response

/**
 * Installs a deterministic fetch stub. Routes are matched by (method, url
 * startsWith) pairs given in priority order.
 */
export function installFetchStub(routes: Array<{ method: string; match: string; handler: RouteHandler }>) {
  const calls: FetchCall[] = []
  const stub = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = (init?.method ?? 'GET').toUpperCase()
    const call: FetchCall = { url, method }
    if (typeof init?.body === 'string') {
      try {
        call.body = JSON.parse(init.body)
      } catch {
        call.body = init.body
      }
    }
    calls.push(call)

    const route = routes.find((r) => r.method === method && url.includes(r.match))
    if (!route) {
      return new Response(JSON.stringify({ error: { code: 'no_route', message: `No stub route for ${method} ${url}` } }), {
        status: 500,
        headers: { 'Content-Type': 'application/json' },
      })
    }
    const result = await route.handler(call)
    if (result instanceof Response) return result
    return new Response(result.body, {
      status: result.status ?? 200,
      headers: {
        'Content-Type': result.contentType ?? 'application/json',
        ...(result.headers ?? {}),
      },
    })
  })

  vi.stubGlobal('fetch', stub)
  return { calls, restore: () => vi.unstubAllGlobals() }
}

/** Simulates an unreachable backend (fetch rejects with TypeError). */
export function installUnreachableFetch() {
  const stub = vi.fn(async () => {
    throw new TypeError('Failed to fetch')
  })
  vi.stubGlobal('fetch', stub)
  return { restore: () => vi.unstubAllGlobals() }
}

/** Simulates the backend accepting the connection but never answering. */
export function installTimeoutFetch() {
  const stub = vi.fn((_input: RequestInfo | URL, init?: RequestInit) => {
    return new Promise<Response>((_resolve, reject) => {
      init?.signal?.addEventListener('abort', () => {
        reject(new DOMException('The operation was aborted.', 'AbortError'))
      })
    })
  })
  vi.stubGlobal('fetch', stub)
  return { restore: () => vi.unstubAllGlobals() }
}
