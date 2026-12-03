import { expect, test } from 'vitest'
import { ref } from 'vue'

import { useBrowserPages } from '@/composables/useUrlPage'
import { useUrlSearch } from '@/composables/useUrlSearch'
import { useUrlSorting } from '@/composables/useUrlSorting'
import { i18n } from '@/i18n'
import { settled, withRouter } from '@/testHelpers'

const numbers = (count: number) => Array.from({ length: count }, (_, index) => index + 1)

test('shows the rows of the page in the URL', async () => {
  i18n.global.locale.value = 'en'
  const { router, result: list } = await withRouter('/list?page=2', () => useBrowserPages(numbers(120), ref(null)))
  expect([list.page.value, list.pageCount.value, list.pageText.value?.toLowerCase()]).toEqual([2, 3, 'page 2 of 3'])
  expect([list.pageRows.value[0], list.pageRows.value.length]).toEqual([51, 50])

  list.page.value = 3
  await settled()
  expect(router.currentRoute.value.fullPath).toBe('/list?page=3')
  expect(list.pageRows.value.length).toBe(20)
})

test.each([0, 1, 50])('%i rows are one page', async (count) => {
  const { result: list } = await withRouter('/list', () => useBrowserPages(numbers(count), ref(null)))
  expect([list.pageCount.value, list.pageText.value, list.pageRows.value.length]).toEqual([1, null, count])
})

test('a page that does not exist shows the last one, also while the rows still load', async () => {
  const rows = ref<number[]>([])
  const { result: list } = await withRouter('/list?page=9', () => useBrowserPages(rows, ref(null)))
  expect([list.page.value, list.pageRows.value]).toEqual([1, []])
  rows.value = numbers(60)
  expect([list.page.value, list.pageRows.value.length]).toEqual([2, 10])
})

test('another search or sorting begins with the first page', async () => {
  const { router, result } = await withRouter('/list?page=3', () => ({
    query: useUrlSearch(),
    sorting: useUrlSorting({ keys: ['name', 'players'], initialKey: 'players', initialDirection: -1 }),
  }))
  result.query.value = 'portal'
  await settled()
  expect(router.currentRoute.value.fullPath).toBe('/list?q=portal')

  await router.push('/list?page=3')
  result.sorting.sortBy('name')
  await settled()
  expect(router.currentRoute.value.fullPath).toBe('/list?sort=-name')
})
