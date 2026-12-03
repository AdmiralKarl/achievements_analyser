import { expect, test } from 'vitest'

import { useUrlSorting } from '@/composables/useUrlSorting'
import { settled, withRouter } from '@/testHelpers'

const open = (path: string) =>
  withRouter(path, () =>
    useUrlSorting({ keys: ['name', 'playtime', 'last'], initialKey: 'last', initialDirection: -1, firstDirection: (key) => (key === 'name' ? 1 : -1) }),
  )

test.each([
  ['/list', '-last'],
  ['/list?sort=last', 'last'],
  ['/list?sort=-playtime', '-playtime'],
  ['/list?sort=-price', '-last'],
])('%s sorts by %s', async (path, expected) => {
  const { result: sorting } = await open(path)
  expect(sorting.param.value).toBe(expected)
})

test('choosing writes to the URL, the initial sorting is left out, and "back" brings the one before', async () => {
  const { router, result: sorting } = await open('/list?q=portal')
  sorting.sortBy('name')
  await settled()
  expect(router.currentRoute.value.fullPath).toBe('/list?q=portal&sort=name')
  sorting.toggleDirection()
  await settled()
  expect(router.currentRoute.value.fullPath).toBe('/list?q=portal&sort=-name')
  sorting.sortBy('last')
  await settled()
  expect(router.currentRoute.value.fullPath).toBe('/list?q=portal')

  router.back()
  await settled()
  expect(sorting.param.value).toBe('-name')
})

test('the next page keeps its own sorting', async () => {
  const { router } = await open('/list?sort=name')
  await router.push('/other?sort=rarity')
  await settled()
  expect(router.currentRoute.value.fullPath).toBe('/other?sort=rarity')
})
