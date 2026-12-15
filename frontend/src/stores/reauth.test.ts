import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { ApiError } from '@/api/client'
import { useReauthStore } from '@/stores/reauth'
import { settled, stubFetch, type FakeRequest } from '@/testHelpers'

const REAUTH = new ApiError(403, 'reauth_required', {})
const error = (status: number, code: string | null) => ({ meta: { code: status }, response: { errors: ['x'], code } })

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

/** Confirms the open dialog with the server's answer to POST /api/auth/verify */
async function confirmWith(status: number): Promise<unknown> {
  const reauth = useReauthStore()
  const confirmed = reauth.confirm('my password').catch((caught: unknown) => caught)
  await settled()
  const verify = requests.at(-1)
  expect(verify?.path).toBe('/api/auth/verify')
  await verify?.answer(status === 200 ? {} : error(status, null), status)
  return confirmed
}

describe('ensureFresh', () => {
  it('asks nothing while the password still counts', async () => {
    const reauth = useReauthStore()
    const fresh = reauth.ensureFresh()
    await settled()

    await requests[0]?.answer({ fresh_seconds: 412 })

    expect(await fresh).toBe(true)
    expect(reauth.asking).toBe(false)
  })

  it('asks for the password once it has run out', async () => {
    const reauth = useReauthStore()
    const fresh = reauth.ensureFresh()
    await settled()
    await requests[0]?.answer({ fresh_seconds: 0 })

    expect(reauth.asking).toBe(true)
    await confirmWith(200)

    expect(await fresh).toBe(true)
    expect(reauth.asking).toBe(false)
  })
})

describe('needsPassword and verify', () => {
  it('needs the password once it has run out, without opening the dialog', async () => {
    const reauth = useReauthStore()
    const needed = reauth.needsPassword()
    await settled()

    await requests[0]?.answer({ fresh_seconds: 0 })

    expect(await needed).toBe(true)
    expect(reauth.asking).toBe(false)
  })

  it('needs no password while it still counts', async () => {
    const reauth = useReauthStore()
    const needed = reauth.needsPassword()
    await settled()

    await requests[0]?.answer({ fresh_seconds: 412 })

    expect(await needed).toBe(false)
  })

  it('verify throws for a wrong password and opens no dialog', async () => {
    const reauth = useReauthStore()
    const verified = reauth.verify('wrong').catch((caught: unknown) => caught)
    await settled()

    expect(requests[0]?.path).toBe('/api/auth/verify')
    await requests[0]?.answer(error(400, null), 400)

    expect(await verified).toBeInstanceOf(ApiError)
    expect(reauth.asking).toBe(false)
  })
})

describe('askPassword', () => {
  it('is false when the user cancels', async () => {
    const reauth = useReauthStore()
    const asked = reauth.askPassword()

    reauth.cancel()

    expect(await asked).toBe(false)
    expect(reauth.asking).toBe(false)
  })

  it('stays open after a wrong password', async () => {
    const reauth = useReauthStore()
    const asked = reauth.askPassword()

    const refused = await confirmWith(400)

    expect(refused).toBeInstanceOf(ApiError)
    expect(reauth.asking).toBe(true)
    await confirmWith(200)
    expect(await asked).toBe(true)
  })

  it('shows one dialog for everyone who asks at the same time', async () => {
    const reauth = useReauthStore()
    const first = reauth.askPassword()
    const second = reauth.askPassword()

    await confirmWith(200)

    expect(await first).toBe(true)
    expect(await second).toBe(true)
  })
})

describe('withFreshLogin', () => {
  it('sends the change once more after the password was confirmed', async () => {
    const reauth = useReauthStore()
    const change = vi.fn().mockRejectedValueOnce(REAUTH).mockResolvedValueOnce('saved')

    const result = reauth.withFreshLogin(change)
    await settled()
    expect(reauth.asking).toBe(true)
    await confirmWith(200)

    expect(await result).toBe('saved')
    expect(change).toHaveBeenCalledTimes(2)
  })

  it('throws the server answer if the user cancels', async () => {
    const reauth = useReauthStore()
    const change = vi.fn().mockRejectedValue(REAUTH)

    const result = reauth.withFreshLogin(change).catch((caught: unknown) => caught)
    await settled()
    reauth.cancel()

    expect(await result).toBe(REAUTH)
    expect(change).toHaveBeenCalledTimes(1)
  })

  it('asks nothing on other errors', async () => {
    const reauth = useReauthStore()
    const taken = new ApiError(409, 'name_taken', {})

    const result = await reauth.withFreshLogin(() => Promise.reject(taken)).catch((caught: unknown) => caught)

    expect(result).toBe(taken)
    expect(reauth.asking).toBe(false)
  })
})
