import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { effectScope, nextTick, ref, type EffectScope } from 'vue'

import { useProfileGames } from '@/composables/usePlayerProfile'
import { i18n } from '@/i18n'
import { settled, stubFetch, withRouter, type FakeRequest } from '@/testHelpers'

let requests: FakeRequest[]
let scope: EffectScope

beforeEach(() => {
  requests = stubFetch()
  scope = effectScope()
})

afterEach(() => {
  // Otherwise the watchers of one test would still ask in the next
  scope.stop()
  vi.unstubAllGlobals()
})

async function open() {
  const accountId = ref(7)
  const { result } = await withRouter('/list', () => scope.run(() => useProfileGames(() => `/api/accounts/${accountId.value}`)))
  if (result === undefined) throw new Error('scope already stopped')
  const games = result
  await settled()
  return { accountId, games }
}

const paths = () => requests.map((request) => request.path.split('?')[0])

test('nothing is loaded until a sub-page asks, and then only once', async () => {
  const { games } = await open()
  expect(requests).toHaveLength(0)

  const first = games()
  const second = games()
  await settled()
  expect(paths()).toEqual(['/api/accounts/7/games'])

  await requests[0]?.answer([{ app_id: 620 }])
  expect([first.data.value, second.data.value]).toEqual([[{ app_id: 620 }], [{ app_id: 620 }]])
})

test('another account starts empty and loads its own games; another language loads them again', async () => {
  const { accountId, games } = await open()
  const shared = games()
  await settled()
  await requests[0]?.answer([{ app_id: 620 }])

  accountId.value = 8
  await nextTick()
  expect(shared.data.value).toBeNull()
  await settled()
  expect(paths()).toEqual(['/api/accounts/7/games', '/api/accounts/8/games'])

  const before = i18n.global.locale.value
  try {
    i18n.global.locale.value = before === 'de' ? 'en' : 'de'
    await settled()
    expect(paths()).toEqual(['/api/accounts/7/games', '/api/accounts/8/games', '/api/accounts/8/games'])
  } finally {
    i18n.global.locale.value = before
  }
})
