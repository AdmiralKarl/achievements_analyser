import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { effectScope, nextTick, ref } from 'vue'

import { REQUEST_TIMEOUT_MS } from '@/api/client'
import { useAnswer } from '@/composables/useAnswer'
import { i18n } from '@/i18n'
import { settled, stubFetch, type FakeRequest } from '@/testHelpers'

let requests: FakeRequest[]

beforeEach(() => {
  requests = stubFetch()
})

afterEach(() => {
  vi.unstubAllGlobals()
})

function request(index: number) {
  const found = requests[index]
  if (found === undefined) throw new Error(`No request ${index}`)
  return found
}
const asked = () => requests.map(({ path }) => path)

test('asks at once and gives the answer', async () => {
  const { data, loading, error } = useAnswer<string>('/api/a')
  expect(asked()).toEqual(['/api/a'])
  expect([data.value, loading.value, error.value]).toEqual([null, true, null])

  await request(0).answer('A')
  expect([data.value, loading.value, error.value]).toEqual(['A', false, null])
})

test('asks again when the path changes and keeps the last answer meanwhile', async () => {
  const path = ref('/api/a')
  const { data, loading } = useAnswer<string>(path)
  await request(0).answer('A')

  path.value = '/api/b'
  await nextTick()
  expect(asked()).toEqual(['/api/a', '/api/b'])
  expect([data.value, loading.value]).toEqual(['A', true])

  await request(1).answer('B')
  expect([data.value, loading.value]).toEqual(['B', false])
})

test('an older answer arriving late does not replace a newer one', async () => {
  const path = ref('/api/a')
  const { data } = useAnswer<string>(path)
  path.value = '/api/b'
  await nextTick()

  await request(1).answer('B')
  await request(0).answer('A')
  expect(data.value).toBe('B')
})

test('an older answer does not end the waiting for the newer one, nor does its error show', async () => {
  const path = ref('/api/a')
  const { data, loading, error } = useAnswer<string>(path)
  path.value = '/api/b'
  await nextTick()

  await request(0).answer({}, 404)
  expect([data.value, loading.value, error.value]).toEqual([null, true, null])
})

test('an error is shown until the next request', async () => {
  const path = ref('/api/a')
  const { data, loading, error } = useAnswer<string>(path)
  await request(0).answer({}, 500)
  expect([data.value, loading.value]).toEqual([null, false])
  expect(error.value).toBe(i18n.global.t('errors.internal_error'))

  path.value = '/api/b'
  await nextTick()
  expect(error.value).toBeNull()
})

test('asks for nothing while the path is null and keeps the last answer', async () => {
  const path = ref<string | null>(null)
  const { data, loading } = useAnswer<string>(path)
  expect([asked(), loading.value]).toEqual([[], false])

  path.value = '/api/a'
  await nextTick()
  await request(0).answer('A')
  path.value = null
  await nextTick()
  expect([asked(), data.value, loading.value]).toEqual([['/api/a'], 'A', false])
})

test('says whether the error is a 404, and forgets it once nothing is asked for', async () => {
  const path = ref<string | null>('/api/a')
  const { error, notFound } = useAnswer<string>(path)
  await request(0).answer({}, 404)
  expect([error.value, notFound.value]).toEqual([i18n.global.t('errors.not_found'), true])

  path.value = '/api/b'
  await nextTick()
  await request(1).answer({}, 500)
  expect([error.value, notFound.value]).toEqual([i18n.global.t('errors.internal_error'), false])

  path.value = null
  await nextTick()
  expect([error.value, notFound.value]).toEqual([null, false])
})

test('asks for the same path again on reload, and the newer of two answers counts', async () => {
  const { data, loading, reload } = useAnswer<string>('/api/a')
  reload()
  expect(asked()).toEqual(['/api/a', '/api/a'])

  await request(1).answer('new')
  await request(0).answer('old')
  expect([data.value, loading.value]).toEqual(['new', false])
})

test('aborts the older request when the path changes or on reload, and shows no error for it', async () => {
  const path = ref('/api/a')
  const { error, reload } = useAnswer<string>(path)
  path.value = '/api/b'
  await nextTick()
  expect(request(0).signal?.aborted).toBe(true)

  reload()
  expect([request(1).signal?.aborted, request(2).signal?.aborted]).toEqual([true, false])
  await settled()
  expect(error.value).toBeNull()
})

test('aborts the request when its scope ends, e.g. the page is left', async () => {
  const scope = effectScope()
  const answer = scope.run(() => useAnswer<string>('/api/a'))
  scope.stop()
  expect(request(0).signal?.aborted).toBe(true)
  await settled()
  expect(answer?.error.value).toBeNull()
})

test('a request that hangs ends after the timeout as "server not reachable"', async () => {
  vi.useFakeTimers()
  try {
    const { loading, error } = useAnswer<string>('/api/a')
    await vi.advanceTimersByTimeAsync(REQUEST_TIMEOUT_MS)
    expect([loading.value, error.value]).toEqual([false, i18n.global.t('errors.unreachable')])
  } finally {
    vi.useRealTimers()
  }
})
