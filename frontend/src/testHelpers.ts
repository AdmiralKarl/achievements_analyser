/** For the tests (*.test.ts) only: the two outer limits most composables have, the API and the router */
import { vi } from 'vitest'
import { createApp } from 'vue'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'

export interface FakeRequest {
  path: string
  /** Aborted when the caller no longer wants the answer, or after the timeout */
  signal: AbortSignal | null
  answer: (data: unknown, status?: number) => Promise<void>
}

/** Replaces fetch; the returned list gets every request, and a test answers them when it wants to. Undo: vi.unstubAllGlobals */
export function stubFetch(): FakeRequest[] {
  const requests: FakeRequest[] = []
  vi.stubGlobal('fetch', (path: string, init?: RequestInit) =>
    new Promise<Response>((resolve, reject) => {
      const signal = init?.signal ?? null
      // Like the real fetch: an abort ends the request with the signal's reason
      signal?.addEventListener('abort', () => reject(signal.reason as Error))
      requests.push({
        path,
        signal,
        answer: async (data, status = 200) => {
          resolve(Response.json(data, { status }))
          // By then the composable has seen it
          await settled()
        },
      })
    }),
  )
  return requests
}

/** Answers have arrived, navigations have ended and the watchers have run */
export const settled = (): Promise<void> => new Promise((done) => setTimeout(done))

/** Calls a composable that needs the router, on the page `path` of an app with the pages /list and /other */
export async function withRouter<T>(path: string, composable: () => T): Promise<{ router: Router; result: T }> {
  const router = createRouter({ history: createMemoryHistory(), routes: ['/list', '/other'].map((page) => ({ path: page, component: {} })) })
  const app = createApp({})
  app.use(router)
  await router.push(path)
  return { router, result: app.runWithContext(composable) }
}
