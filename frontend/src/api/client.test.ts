import { afterEach, expect, test, vi } from 'vitest'

import { ApiError, getJson } from '@/api/client'
import { errorMessage } from '@/api/errorMessage'
import { i18n } from '@/i18n'

afterEach(() => {
  vi.unstubAllGlobals()
})

function answerWith(response: Response): void {
  vi.stubGlobal('fetch', () => Promise.resolve(response))
}

test('a 2xx answer without JSON is an error that reads as "not reachable"', async () => {
  answerWith(new Response('<html>Maintenance</html>', { status: 200, headers: { 'Content-Type': 'text/html' } }))

  const caught: unknown = await getJson('/api/me').catch((error: unknown) => error)

  expect(caught).toBeInstanceOf(Error)
  expect(caught).not.toBeInstanceOf(ApiError)
  expect(errorMessage(caught)).toBe(i18n.global.t('errors.unreachable'))
})

test('204 without a body is a normal answer', async () => {
  answerWith(new Response(null, { status: 204 }))

  await expect(getJson('/api/groups/1')).resolves.toBeNull()
})

test('an error without JSON is still an ApiError with its status', async () => {
  answerWith(new Response('Bad Gateway', { status: 502 }))

  await expect(getJson('/api/me')).rejects.toMatchObject({ status: 502, code: null })
})
