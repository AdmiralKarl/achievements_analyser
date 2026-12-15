import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { effectScope, nextTick, ref } from 'vue'

import { useDebounced } from '@/composables/useDebounced'

beforeEach(() => {
  vi.useFakeTimers()
})

afterEach(() => {
  vi.useRealTimers()
})

test('begins with the value, and follows once it rests', async () => {
  const typed = ref('p')
  const rested = useDebounced(() => typed.value, 300)
  expect(rested.value).toBe('p')

  for (const text of ['po', 'por', 'port']) {
    typed.value = text
    await nextTick()
    vi.advanceTimersByTime(200)
  }
  expect(rested.value).toBe('p')
  vi.advanceTimersByTime(100)
  expect(rested.value).toBe('port')
})

test('nothing happens after the page is gone', async () => {
  const typed = ref('a')
  const scope = effectScope()
  const rested = scope.run(() => useDebounced(() => typed.value, 300))
  typed.value = 'b'
  await nextTick()
  scope.stop()
  vi.advanceTimersByTime(1000)
  expect(rested?.value).toBe('a')
})
