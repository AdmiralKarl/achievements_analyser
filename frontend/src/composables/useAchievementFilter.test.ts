import { expect, test } from 'vitest'
import { ref, shallowRef } from 'vue'

import type { GameAchievement, GameAchievementSet, GameHead } from '@/api/types'
import { useAchievementFilter } from '@/composables/useAchievementFilter'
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
