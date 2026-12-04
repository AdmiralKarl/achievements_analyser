import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { ref } from 'vue'

import { usePagedList } from '@/composables/usePagedList'
import { i18n } from '@/i18n'
import { settled, stubFetch, withRouter, type FakeRequest } from '@/testHelpers'

interface Answer {
  total: number
  page: number
  page_size: number
}

let requests: FakeRequest[]

beforeEach(() => {
  requests = stubFetch()
  i18n.global.locale.value = 'en'
})

afterEach(() => {
  vi.unstubAllGlobals()
})

const open = (path: string, query: Record<string, string> = {}) =>
  withRouter(path, () => usePagedList<Answer>(() => ({ path: '/api/list', query }), ref(null)))

/** The query of the latest request */
const asked = () => Object.fromEntries(new URL(requests.at(-1)?.path ?? '', 'http://localhost').searchParams)
const answer = (total: number, page: number) => requests.at(-1)?.answer({ total, page, page_size: 50 })

test('asks for the page in the URL, with the language and the list’s own parameters', async () => {
  await open('/list?page=2', { rare: '1' })
  expect(asked()).toEqual({ lang: 'english', page: '2', page_size: '50', rare: '1' })
})

test('asks for nothing while there is no request', async () => {
  const searched = ref<string | null>(null)
  const { result: list } = await withRouter('/list', () =>
    usePagedList<Answer>(() => (searched.value === null ? null : { path: '/api/list', query: { q: searched.value } }), ref(null)),
  )
  expect(requests).toEqual([])

  searched.value = 'portal'
  await settled()
  expect(asked().q).toBe('portal')
  await answer(1, 1)
  searched.value = null
  await settled()
  expect([requests.length, list.url.value, list.result.value?.total]).toEqual([1, null, 1])
})

test.each([
  [0, 1, null],
  [50, 1, null],
  [51, 2, 'page 1 of 2'],
])('%i rows are %i pages', async (total, pages, text) => {
  const { result: list } = await open('/list')
  expect(list.pageCount.value).toBe(1)
  await answer(total, 1)
  expect([list.pageCount.value, list.pageText.value?.toLowerCase() ?? null]).toEqual([pages, text])
})

test('another page is a new history entry, the first one is not in the URL', async () => {
  const { router, result: list } = await open('/list?game=620')
  list.page.value = 3
  await settled()
  expect(router.currentRoute.value.fullPath).toBe('/list?game=620&page=3')
  expect(asked().page).toBe('3')

  list.page.value = 1
  await settled()
  expect(router.currentRoute.value.fullPath).toBe('/list?game=620')

  router.back()
  await settled()
  expect(list.page.value).toBe(3)
})

test('other filters begin with the first page', async () => {
  const { router, result: list } = await open('/list?page=3')
  list.setFilters({ game: '620' })
  await settled()
  expect(router.currentRoute.value.fullPath).toBe('/list?game=620')
})

test('a page that does not exist becomes the last one, and "back" leads away from it', async () => {
  const { router, result: list } = await open('/other')
  await router.push('/list?page=9999')
  await settled()
  await answer(120, 9999)
  expect(router.currentRoute.value.fullPath).toBe('/list?page=3')
  expect(asked().page).toBe('3')
  await answer(120, 3)
  expect(list.page.value).toBe(3)

  router.back()
  await settled()
  expect(router.currentRoute.value.fullPath).toBe('/other')
})
