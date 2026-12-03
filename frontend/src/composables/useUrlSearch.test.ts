import { expect, test } from 'vitest'

import { useUrlSearch } from '@/composables/useUrlSearch'
import { settled, withRouter } from '@/testHelpers'

test('begins with the text of the URL', async () => {
  const { result: query } = await withRouter('/list?q=half-life', useUrlSearch)
  expect(query.value).toBe('half-life')
})

test('typing makes no history entries, and the field keeps a space at the end', async () => {
  const { router, result: query } = await withRouter('/other', useUrlSearch)
  await router.push('/list')
  for (const text of ['h', 'ha', 'half', 'half ']) {
    query.value = text
    await settled()
  }
  expect(query.value).toBe('half ')
  expect(router.currentRoute.value.fullPath).toBe('/list?q=half')

  router.back()
  await settled()
  expect(router.currentRoute.value.fullPath).toBe('/other')
})

test('an empty field is not in the URL', async () => {
  const { router, result: query } = await withRouter('/list?q=portal', useUrlSearch)
  query.value = ' '
  await settled()
  expect(router.currentRoute.value.fullPath).toBe('/list')
})

test('follows "back"', async () => {
  const { router, result: query } = await withRouter('/list?q=portal', useUrlSearch)
  await router.push('/list?q=braid')
  await settled()
  expect(query.value).toBe('braid')
  router.back()
  await settled()
  expect(query.value).toBe('portal')
})
