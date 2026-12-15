import { expect, test } from 'vitest'
import { ref, shallowRef } from 'vue'

import type { GameAchievement, GameAchievementSet, GameHead, GameOwner } from '@/api/types'
import { useAchievementFilter } from '@/composables/useAchievementFilter'
import type { CompareMode } from '@/composables/useGamePage'
import { settled, withRouter } from '@/testHelpers'

const achievement = (apiName: string, percent: number): GameAchievement => ({
  api_name: apiName,
  name: `The ${apiName}`,
  description: null,
  hidden: false,
  icon_url: '',
  icon_gray_url: '',
  global_percent: percent,
})
const SETS: GameAchievementSet[] = [
  { set_id: 0, name: null, dlc_app_id: null, achievements: [achievement('winter', 5), achievement('autumn', 80), achievement('spring', 30)] },
  { set_id: 1, name: 'Extra', dlc_app_id: 11, achievements: [achievement('summer', 50)] },
]

/** "autumn" is had by everyone, "winter" by nobody; the chosen player has "autumn" and "spring" */
async function open(path: string, selected: Record<string, string | null> | null = { autumn: null, spring: null }) {
  const appId = ref(10)
  const selectedUnlocks = ref(selected)
  const { router, result } = await withRouter(path, () =>
    useAchievementFilter(appId, {
      head: shallowRef<GameHead | null>(null),
      sets: shallowRef<GameAchievementSet[] | null>(SETS),
      haveOf: (name) => (name === 'winter' ? [] : [{ owner: { account_id: 1, name: 'Jan', avatar_url: null, playtime_minutes: 0 }, at: null }]),
      everyoneHas: (name) => name === 'autumn',
      started: shallowRef([]),
      compareMode: ref<CompareMode>('none'),
      selectedUnlocks,
    }),
  )
  const shown = () => result.filteredSets.value.map(({ matching }) => matching.map((item) => item.achievement.api_name))
  return { appId, router, selectedUnlocks, shown, ...result }
}

test.each([
  ['/list', [['winter', 'autumn', 'spring'], ['summer']]],
  ['/list?filter=open', [['winter'], ['summer']]],
  ['/list?filter=nobody', [['winter'], []]],
  ['/list?filter=everyone', [['autumn'], []]],
  ['/list?filter=wrong', [['winter', 'autumn', 'spring'], ['summer']]],
  ['/list?sort=-percent', [['autumn', 'spring', 'winter'], ['summer']]],
  ['/list?sort=name&filter=open', [['winter'], ['summer']]],
])('%s', async (path, expected) => {
  const { shown } = await open(path)
  expect(shown()).toEqual(expected)
})

test('"open" counts as "all" while nobody with known unlocks is chosen', async () => {
  const { filter, selectedUnlocks } = await open('/list?filter=open', null)
  expect(filter.value).toBe('all')
  selectedUnlocks.value = {}
  expect(filter.value).toBe('open')
})

test('the filter is written to the URL next to the chosen player, "all" is left out', async () => {
  const { router, filter } = await open('/list?account=1')
  filter.value = 'nobody'
  await settled()
  expect(router.currentRoute.value.fullPath).toBe('/list?account=1&filter=nobody')
  filter.value = 'all'
  await settled()
  expect(router.currentRoute.value.fullPath).toBe('/list?account=1')
})

test('search and filter work together; another game begins without a search', async () => {
  const { appId, search, searching, shown } = await open('/list?filter=open')
  search.value = 'winter'
  expect([shown(), searching.value]).toEqual([[['winter'], []], true])
  appId.value = 20
  await settled()
  expect([search.value, searching.value]).toEqual(['', false])
})

// --- With a group ---

const player = (id: number, name: string, apiNames: string[]): GameOwner => ({
  account_id: id,
  name,
  avatar_url: null,
  playtime_minutes: 60,
  achievements_status: 'fetched',
  unlocks: Object.fromEntries(apiNames.map((apiName) => [apiName, null])),
})
const ALICE = player(7, 'Alice', ['autumn', 'spring'])
const BERND = player(8, 'Bernd', ['autumn', 'summer'])
const CLARA = player(9, 'Clara', ['autumn', 'summer'])

async function openWithGroup(path: string, mode: CompareMode, started: GameOwner[]) {
  const haveOf = (name: string) => started.filter((owner) => name in (owner.unlocks ?? {})).map((owner) => ({ owner, at: null }))
  const compareMode = ref(mode)
  const { result } = await withRouter(path, () =>
    useAchievementFilter(ref(10), {
      head: shallowRef<GameHead | null>(null),
      sets: shallowRef<GameAchievementSet[] | null>(SETS),
      haveOf,
      everyoneHas: (name) => haveOf(name).length === started.length,
      started: shallowRef(started),
      compareMode,
      selectedUnlocks: ref(null),
    }),
  )
  const shown = () => result.filteredSets.value.flatMap(({ matching }) => matching.map((item) => item.achievement.api_name))
  const options = () => result.filterOptions.value.map(({ key, name, count }) => [key, name, count])
  return { compareMode, shown, options, ...result }
}

test('a group: only one, everyone or nobody has it, with the number of achievements', async () => {
  const { options, shown, filter } = await openWithGroup('/list?filter=one', 'group', [ALICE, BERND, CLARA])
  expect(options()).toEqual([
    ['all', null, 4],
    ['one', null, 1],
    ['everyone', null, 1],
    ['nobody', null, 1],
    ['open', null, null],
  ])
  expect(shown()).toEqual(['spring'])
  filter.value = 'everyone'
  await settled()
  expect(shown()).toEqual(['autumn'])
})

test('two players: one filter for each of them instead of "only one"', async () => {
  const { options, shown } = await openWithGroup('/list?filter=only-8', 'pair', [ALICE, BERND])
  expect(options()).toEqual([
    ['all', null, 4],
    ['only-7', 'Alice', 1],
    ['only-8', 'Bernd', 1],
    ['everyone', null, 1],
    ['nobody', null, 1],
    ['open', null, null],
  ])
  expect(shown()).toEqual(['summer'])
})

test('a filter that does not fit the chosen players counts as "all"', async () => {
  const { filter, compareMode } = await openWithGroup('/list?filter=only-8', 'pair', [ALICE, BERND])
  expect(filter.value).toBe('only-8')
  compareMode.value = 'none'
  expect(filter.value).toBe('all')
})
