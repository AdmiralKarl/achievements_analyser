import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { nextTick, ref } from 'vue'

import type { AccountVisibility, GameOwner } from '@/api/types'
import { loadChosenGroup } from '@/composables/useChosenGroup'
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
  const { router, result: page } = await withRouter(path, () => useGamePage(appId, loadChosenGroup()))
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

// --- With a group ---

const member = (id: number, leftOut: string | null = null) => ({ account_id: id, name: `Player ${id}`, left_out: leftOut })
const account = (id: number, visibility: AccountVisibility = 'public') => ({ account_id: id, name: `Player ${id}`, visibility })

test('a group: what it reached together, and who is in no row', async () => {
  const { page } = await open('/list?group=3')
  expect(requests.map((request) => request.path)).toContain('/api/games/10/accounts?group=3')
  await answer('/api/groups/3', { group_id: 3, members: [member(1), member(2), member(3), member(4), member(5, 'profile_private')] })
  await answer('/api/games/10', { app_id: 10, achievements: { total: 10 } })
  await answer('/api/games/10/accounts', [owner(1, { A: null, B: null }), owner(2, { B: null, C: null, D: null }), owner(3, {})])

  expect(page.compareMode.value).toBe('group')
  expect(page.together.value).toEqual({ unlocked: 4, progress: { joint: 0.4, best: 0.3 }, playtimeMinutes: 120 })
  expect(page.membersWithout.value.unlocks.map((entry) => entry.account_id)).toEqual([3])
  // The one who is left out everywhere is named by GroupBar
  expect(page.membersWithout.value.game.map((entry) => entry.account_id)).toEqual([4])
})

test('two players are a pair only if both started the game', async () => {
  const { router, page } = await open('/list?members=1,2')
  await answer('/api/groups/compare', { group_id: null, members: [member(1), member(2)] })
  await answer('/api/games/10/accounts', [owner(1, { A: null }), owner(2, {})])
  expect(page.compareMode.value).toBe('group')

  await router.push('/list?members=1,3')
  await nextTick()
  // Nothing of the last comparison stays
  expect(page.owners.value).toBeNull()
  await answer('/api/groups/compare', { group_id: null, members: [member(1), member(3)] })
  await answer('/api/games/10/accounts', [owner(1, { A: null }), owner(3, { A: null })])
  expect(page.compareMode.value).toBe('pair')

  await router.push('/list')
  await nextTick()
  expect([page.compareMode.value, page.together.value]).toEqual(['none', null])
})

test.each([
  ['/list?account=7', account(7, 'profile_private'), 'private'],
  ['/list?account=7', account(7), 'notOwned'],
  ['/list?account=7&group=3', account(7), 'notInGroup'],
  ['/list?account=1&group=3', account(1), 'notOwned'],
  ['/list?account=5&group=3', account(5, 'game_details_hidden'), 'hidden'],
  ['/list?account=5&group=3', account(5, 'unknown'), 'hidden'],
])('why the chosen account is not among the owners: %s is %s', async (path, profile, reason) => {
  const { page } = await open(path)
  if (path.includes('group')) await answer('/api/groups/3', { group_id: 3, members: [member(1), member(5, 'game_details_hidden')] })
  await answer('/api/games/10/accounts', [])
  await answer(`/api/accounts/${profile.account_id}`, profile)
  expect(page.noOwnerReason.value).toBe(reason)
})
