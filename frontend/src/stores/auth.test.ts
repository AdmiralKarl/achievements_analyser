import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { ApiError } from '@/api/client'
import { useAuthStore } from '@/stores/auth'
import { settled, stubFetch, type FakeRequest } from '@/testHelpers'

const error = (status: number) => ({ meta: { code: status }, response: { errors: ['x'] } })

let requests: FakeRequest[]

beforeEach(() => {
  setActivePinia(createPinia())
  requests = stubFetch()
  // The CSRF token of the writing request comes from the cookie
  vi.stubGlobal('document', { cookie: 'XSRF-TOKEN=token' })
})

afterEach(() => {
  vi.unstubAllGlobals()
})

/** A store with a logged-in user, then the server's answer to POST /api/auth/logout */
async function logoutWith(status: number): Promise<{ auth: ReturnType<typeof useAuthStore>; outcome: unknown }> {
  const auth = useAuthStore()
  auth.user = { username: 'alice', roles: [], accounts: [] }
  const done = auth.logout().then(
    () => 'done',
    (caught: unknown) => caught,
  )
  await settled()
  expect(requests[0]?.path).toBe('/api/auth/logout')
  await requests[0]?.answer(status === 200 ? {} : error(status), status)
  return { auth, outcome: await done }
}

describe('logout', () => {
  it('forgets the user', async () => {
    const { auth, outcome } = await logoutWith(200)

    expect(outcome).toBe('done')
    expect(auth.user).toBeNull()
  })

  it('takes 401 for a session that had ended already', async () => {
    const { auth, outcome } = await logoutWith(401)

    expect(outcome).toBe('done')
    expect(auth.user).toBeNull()
  })

  it('keeps the user if the server fails', async () => {
    const { auth, outcome } = await logoutWith(500)

    expect(outcome).toBeInstanceOf(ApiError)
    expect(auth.user?.username).toBe('alice')
  })
})
