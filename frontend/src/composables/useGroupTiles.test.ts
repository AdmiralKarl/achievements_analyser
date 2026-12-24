import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { computed, ref } from 'vue'

import type { GroupOverview, UnlockedAchievementName } from '@/api/types'
import { useGroupTiles } from '@/composables/useGroupTiles'
import { i18n } from '@/i18n'

type Known = Exclude<GroupOverview, { games: null }>

const TURRET: UnlockedAchievementName = { app_id: 620, api_name: 'ACH.TURRET', name: 'Kein harter Kerl', game_name: 'Portal 2', icon_url: 'a.jpg' }
const LAST = { unlocked_at: '2026-12-18T00:34:00Z', count: 1, achievement: TURRET, account_id: 8 }
const OVERVIEW: Known = {
  games: { total: 12, owned_by_all: 4, complemented: 3 },
  completion: { average: 41.337, started_games: 9, average_all: 33.8 },
  achievements: { unlocked: 951, total: 2459 },
  perfect_games: { total: 2, only_together: 0 },
  not_counted_games: 1,
  rarest: { global_percent: 0.1, count: 1, achievement: TURRET, account_ids: [7] },
  last_unlock: LAST,
}

const members = ['Ada', 'Ben', 'Cleo'].map((name, index) => ({ account_id: 7 + index, name, avatar_url: null, left_out: null }))

const tilesOf = (overview: GroupOverview | null, count = 3) =>
  useGroupTiles({ figures: ref(overview), countedMembers: computed(() => members.slice(0, count)), isPair: computed(() => count === 2) })

/** The value and the line below */
function more(overview: Partial<Known>, key: string): [value: string, sub: string | null] | undefined {
  const tile = tilesOf({ ...OVERVIEW, ...overview }).more.value?.find((candidate) => candidate.key === key)
  return tile && [tile.value, tile.sub]
}

beforeEach(() => {
  i18n.global.locale.value = 'de'
  vi.useFakeTimers({ now: new Date('2026-12-24T12:00:00Z') })
})
afterEach(() => {
  vi.useRealTimers()
})

test('two rows, the second one for the overview', () => {
  const { head, more: second } = tilesOf(OVERVIEW)

  expect(head.value?.map(({ label, value }) => [label, value.replace(/\s/g, ' ')])).toEqual([
    ['Gruppenspiele', '12'],
    ['Gemeinsam freigeschaltet', '951'],
    ['Anteil aller Erfolge', '38,67 %'],
    ['Ø Abschlussquote wie Steam', '41,34 %'],
  ])
  expect(second.value?.map(({ key }) => key)).toEqual(['lastUnlock', 'perfect', 'rarest', 'averageAll'])
})

test('two players have shared games', () => {
  expect(tilesOf(OVERVIEW, 2).head.value?.[0]?.label).toBe('Gemeinsame Spiele')
})

test('the unlocks name the member', () => {
  expect(more({}, 'lastUnlock')).toEqual(['vor 6 Tagen', 'Ben · Kein harter Kerl · Portal 2'])
  expect(more({}, 'rarest')?.[1]).toBe('Ada · Kein harter Kerl · Portal 2')
})

test('several unlocks in the same second are counted', () => {
  expect(more({ last_unlock: { ...LAST, count: 3 } }, 'lastUnlock')?.[1]).toBe('Ben · Kein harter Kerl · Portal 2 +2')
})

test.each([
  ['Ada, Ben · 3 Erfolge teilen sich Platz 1', [7, 8]],
  ['3 Mitglieder · 3 Erfolge teilen sich Platz 1', [7, 8, 9]],
])('of several rarest ones only the number: %s', (text, accountIds) => {
  expect(more({ rarest: { global_percent: 0.1, count: 3, achievement: null, account_ids: accountIds } }, 'rarest')?.[1]).toBe(text)
})

test('the average over all games leaves out those nobody fetched', () => {
  expect(more({}, 'averageAll')?.[1]).toBe('über 11 Spiele mit Erfolgen')
})

test('without any unlock there are dashes', () => {
  const nothing = { rarest: null, last_unlock: null, completion: { average: null, started_games: 0, average_all: null } }

  for (const key of ['lastUnlock', 'rarest', 'averageAll']) expect(more(nothing, key)?.[0]).toBe('–')
  expect(more(nothing, 'lastUnlock')?.[1]).toBeNull()
})

test('no tiles while loading and for fewer than two counted members', () => {
  const none = { games: null, completion: null, achievements: null, perfect_games: null, not_counted_games: null, rarest: null, last_unlock: null }

  for (const overview of [null, none]) {
    const { head, more: second } = tilesOf(overview)
    expect([head.value, second.value]).toEqual([null, null])
  }
})
