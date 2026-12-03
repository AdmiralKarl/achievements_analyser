import { beforeEach, describe, expect, test } from 'vitest'
import { createApp } from 'vue'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'

import { useQueryParams } from '@/composables/useQueryParams'

const SORT = { choices: ['name', 'rarity'], fallback: 'name' } as const

let router: Router
let params: ReturnType<typeof useQueryParams>

beforeEach(async () => {
  router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/list', component: {} }] })
  const app = createApp({})
  app.use(router)
  params = app.runWithContext(useQueryParams)
  await router.push('/list')
})

/** `set` does not wait for the router */
function navigated(): Promise<void> {
  return new Promise((resolve) => {
    const remove = router.afterEach(() => {
      remove()
      resolve()
    })
  })
}

describe('reading', () => {
  test('a value, a missing one and one given twice', async () => {
    await router.push('/list?q=portal&game=1&game=2')
    expect(params.get('q')).toBe('portal')
    expect(params.get('page')).toBeUndefined()
    expect(params.get('game')).toBeUndefined()
  })

  test.each([
    ['1', 1],
    ['4000', 4000],
    ['0', undefined],
    ['-1', undefined],
    ['1.5', undefined],
    ['01', undefined],
    ['1e3', undefined],
    ['', undefined],
    ['99999999999', undefined],
  ])('whole number %j: %j', async (value, expected) => {
    await router.push({ path: '/list', query: { page: value } })
    expect(params.getPositive('page')).toBe(expected)
  })

  test('a choice, else its fallback', async () => {
    expect(params.getChoice('sort', SORT)).toBe('name')
    await router.push('/list?sort=rarity')
    expect(params.getChoice('sort', SORT)).toBe('rarity')
    await router.push('/list?sort=constructor')
    expect(params.getChoice('sort', SORT)).toBe('name')
  })
})

test('set changes several values in one history entry, keeps the others and leaves out undefined', async () => {
  await router.push('/list?q=portal&sort=rarity&page=3')
  const done = navigated()
  params.set({ sort: undefined, page: undefined, game: '620' })
  await done
  expect(router.currentRoute.value.fullPath).toBe('/list?q=portal&game=620')

  const back = navigated()
  router.back()
  await back
  expect(router.currentRoute.value.fullPath).toBe('/list?q=portal&sort=rarity&page=3')
})
