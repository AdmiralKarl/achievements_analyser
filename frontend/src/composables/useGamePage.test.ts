import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { nextTick, ref } from 'vue'

import type { GameOwner } from '@/api/types'
import { useGamePage } from '@/composables/useGamePage'
import { i18n } from '@/i18n'
import { settled, stubFetch, withRouter, type FakeRequest } from '@/testHelpers'

let requests: FakeRequest[]

beforeEach(() => {
  requests = stubFetch()
})

afterEach(() => {
  vi.unstubAllGlobals()
})

/** Answers the latest request for a path, whatever its parameters */
async function answer(path: string, data: unknown, status = 200): Promise<void> {
  const request = requests.filter((candidate) => candidate.path.split('?')[0] === path).at(-1)
  if (request === undefined) throw new Error(`No request for ${path}`)
  await request.answer(data, status)
}

const owner = (id: number, unlocks: GameOwner['unlocks']): GameOwner => ({
  account_id: id,
  name: `Player ${id}`,
  avatar_url: null,
  playtime_minutes: 60,
  achievements_status: unlocks === null ? 'pending' : 'fetched',
  unlocks,
})

async function open(path = '/list') {
  const appId = ref(10)
  const { router, result: page } = await withRouter(path, () => useGamePage(appId))
  return { appId, router, page }
}

test('another game: nothing of the last one stays, and its late answers and errors do not show', async () => {
  const { appId, page } = await open()
  await answer('/api/games/10', { app_id: 10 })
  expect(page.head.value).toEqual({ app_id: 10 })

  appId.value = 20
  await nextTick()
  expect(page.head.value).toBeNull()
  await answer('/api/games/10/achievements', {}, 500)
  await answer('/api/games/10/accounts', [owner(1, {})])
  expect([page.error.value, page.owners.value]).toEqual([null, null])

  await answer('/api/games/20', { app_id: 20 })
  expect(page.head.value).toEqual({ app_id: 20 })
})

test('the error goes once the texts have loaded in another language', async () => {
  const { page } = await open()
  const before = i18n.global.locale.value
  try {
    await answer('/api/games/10', {}, 500)
    expect(page.error.value).not.toBeNull()
    i18n.global.locale.value = before === 'de' ? 'en' : 'de'
    await nextTick()
    await answer('/api/games/10', { app_id: 10 })
    expect(page.error.value).toBeNull()
  } finally {
    i18n.global.locale.value = before
  }
})

test('only owners with an unlock count in "k of n"', async () => {
  const { page } = await open()
  const first = owner(1, { WIN: '2025-01-02T00:00:00Z', LOSE: null })
  const second = owner(2, { WIN: '2025-03-04T00:00:00Z' })
  await answer('/api/games/10/accounts', [first, second, owner(3, {}), owner(4, null)])

  expect(page.started.value).toEqual([first, second])
  expect(page.haveOf('WIN').map((entry) => entry.owner.account_id)).toEqual([1, 2])
  expect(['WIN', 'LOSE', 'NEVER'].map(page.everyoneHas)).toEqual([true, false, false])
  expect(page.ownerProgress.value.map(({ unlocked, lastUnlockedAt }) => [unlocked, lastUnlockedAt])).toEqual([
    [2, '2025-01-02T00:00:00Z'],
    [1, '2025-03-04T00:00:00Z'],
    [0, null],
    [null, null],
  ])
})

test('nobody started the game: no achievement counts as had by everyone', async () => {
  const { page } = await open()
  await answer('/api/games/10/accounts', [owner(1, {})])
  expect(page.everyoneHas('WIN')).toBe(false)
})

test('a chosen owner needs no further request', async () => {
  const { page } = await open('/list?account=1')
  await answer('/api/games/10/accounts', [owner(1, { WIN: null })])
  expect(page.selectedUnlocks.value).toEqual({ WIN: null })
  expect(requests).toHaveLength(3)
})

test('the name of a chosen account that does not own the game comes from its profile', async () => {
  const { router, page } = await open('/list?account=7')
  await answer('/api/games/10/accounts', [owner(1, {})])
  await answer('/api/accounts/7', { account_id: 7, name: 'Seven' })
  expect(page.otherAccount.value?.name).toBe('Seven')

  await router.push('/list?account=8')
  await nextTick()
  expect(page.otherAccount.value).toBeNull()
  await answer('/api/accounts/8', {}, 404)
  expect([page.otherMissing.value, page.error.value]).toEqual([true, null])

  await router.push('/list')
  await settled()
  expect([page.otherMissing.value, page.otherAccount.value]).toEqual([false, null])
})
