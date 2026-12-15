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

/** Answers the requests one after the other, as they come */
async function answer(...answers: [data: unknown, status: number][]): Promise<void> {
  for (const [index, [data, status]] of answers.entries()) {
    await settled()
    await requests[index]?.answer(data, status)
  }
}

describe('login', () => {
  it('loads the user afterwards', async () => {
    const auth = useAuthStore()
    const done = auth.login('alice', 'secret')

    await answer([{ response: { csrf_token: 't' } }, 200], [{}, 200], [{ username: 'alice', roles: [], accounts: [] }, 200])
    await done

    expect(requests.map((request) => request.path)).toEqual(['/api/auth/login', '/api/auth/login', '/api/me'])
    expect(auth.user?.username).toBe('alice')
  })

  it('counts as done if only loading the user fails, and asks again before the next page', async () => {
    const auth = useAuthStore()
    const done = auth.login('alice', 'secret')

    await answer([{ response: { csrf_token: 't' } }, 200], [{}, 200], [error(500), 500])
    await done

    const checkedAgain = auth.ensureChecked()
    await settled()
    expect(requests[3]?.path).toBe('/api/me')
    await requests[3]?.answer({ username: 'alice', roles: [], accounts: [] }, 200)
    await checkedAgain
    expect(auth.user?.username).toBe('alice')
  })
})

describe('changeUsername', () => {
  it('keeps the new name if only loading the user fails', async () => {
    const auth = useAuthStore()
    auth.user = { username: 'alice', roles: [], accounts: [] }
    const done = auth.changeUsername(' \uff21lice2 ')

    await answer([{}, 200], [error(500), 500])
    await done

    expect(requests.map((request) => request.path)).toEqual(['/api/auth/change-username', '/api/me'])
    expect(auth.user.username).toBe('Alice2')
  })
})

describe('roles', () => {
  it.each([
    [[], false, false],
    [['user_manager'], true, false],
    [['queue_manager'], false, true],
    [['user_manager', 'queue_manager'], true, true],
    [['admin'], true, true],
  ] as const)('%j manages users %s and the queue %s', (roles, users, queue) => {
    const auth = useAuthStore()
    auth.user = { username: 'alice', roles: [...roles], accounts: [] }

    expect([auth.managesUsers, auth.managesQueue]).toEqual([users, queue])
  })
})
