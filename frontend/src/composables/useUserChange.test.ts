import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { ref } from 'vue'

import { ApiError } from '@/api/client'
import { useUserChange } from '@/composables/useUserChange'
import { useReauthStore } from '@/stores/reauth'
import { settled } from '@/testHelpers'

beforeEach(() => {
  setActivePinia(createPinia())
})

afterEach(() => {
  vi.restoreAllMocks()
})

test('done: the dialog closes and the page gets the message', async () => {
  const open = ref(true)
  const done = vi.fn()
  const { send, error, busy } = useUserChange(open, done)

  await send(() => Promise.resolve(), () => 'saved')

  expect(open.value).toBe(false)
  expect(done).toHaveBeenCalledWith('saved')
  expect(error.value).toBeNull()
  expect(busy.value).toBe(false)
})

test('refused: the dialog stays open with the error', async () => {
  const open = ref(true)
  const done = vi.fn()
  const refusal = new ApiError(409, 'name_taken', { parameter: 'username' })
  const { send, error } = useUserChange(open, done)

  await send(() => Promise.reject(refusal), () => 'saved')

  expect(open.value).toBe(true)
  expect(done).not.toHaveBeenCalled()
  expect(error.value).toBe(refusal)
})

test('a second click while sending sends nothing', async () => {
  const change = vi.fn(() => new Promise<void>(() => {}))
  const { send } = useUserChange(ref(true), vi.fn())

  void send(change, () => '')
  void send(change, () => '')
  await settled()

  expect(change).toHaveBeenCalledTimes(1)
})

test('the change goes through the password prompt', async () => {
  const withFreshLogin = vi.spyOn(useReauthStore(), 'withFreshLogin')
  const { send } = useUserChange(ref(true), vi.fn())

  await send(() => Promise.resolve(), () => '')

  expect(withFreshLogin).toHaveBeenCalledOnce()
})

test('opening again clears the old error', async () => {
  const open = ref(true)
  const { send, error } = useUserChange(open, vi.fn())
  await send(() => Promise.reject(new Error('x')), () => '')

  open.value = false
  await settled()
  open.value = true
  await settled()

  expect(error.value).toBeNull()
})

test('reset runs each time the dialog opens, also if it is open when it is created', async () => {
  const open = ref(true)
  const reset = vi.fn()
  useUserChange(open, vi.fn(), reset)
  expect(reset).toHaveBeenCalledTimes(1)

  open.value = false
  await settled()
  expect(reset).toHaveBeenCalledTimes(1)

  open.value = true
  await settled()
  expect(reset).toHaveBeenCalledTimes(2)
})
