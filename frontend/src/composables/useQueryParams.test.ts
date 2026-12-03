import { describe, expect, test } from 'vitest'

import { useQueryParams } from '@/composables/useQueryParams'
import { settled, withRouter } from '@/testHelpers'

const SORT = { choices: ['name', 'rarity'], fallback: 'name' } as const

describe('reading', () => {
  test('a value, a missing one and one given twice', async () => {
    const { result: params } = await withRouter('/list?q=portal&game=1&game=2', useQueryParams)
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
    const { result: params } = await withRouter(`/list?page=${value}`, useQueryParams)
    expect(params.getPositive('page')).toBe(expected)
  })

  test.each([
    ['/list', 'name'],
    ['/list?sort=rarity', 'rarity'],
    ['/list?sort=constructor', 'name'],
  ])('a choice, else its fallback: %s', async (path, expected) => {
    const { result: params } = await withRouter(path, useQueryParams)
    expect(params.getChoice('sort', SORT)).toBe(expected)
  })
})

describe('set', () => {
  test('changes several values in one history entry, keeps the others and leaves out undefined', async () => {
    const { router, result: params } = await withRouter('/list?q=portal&sort=rarity&page=3', useQueryParams)
    params.set({ sort: undefined, page: undefined, game: '620' })
    await settled()
    expect(router.currentRoute.value.fullPath).toBe('/list?q=portal&game=620')

    router.back()
    await settled()
    expect(router.currentRoute.value.fullPath).toBe('/list?q=portal&sort=rarity&page=3')
  })

  test('calls right after one another add up, in one history entry', async () => {
    const { router, result: params } = await withRouter('/list?page=3', useQueryParams)
    params.set({ game: '620' })
    params.set({ page: undefined })
    params.set({ sort: 'rarity' })
    await settled()
    expect(router.currentRoute.value.query).toEqual({ game: '620', sort: 'rarity' })

    router.back()
    await settled()
    expect(router.currentRoute.value.fullPath).toBe('/list?page=3')
  })

  test('a later call starts from where the router is then', async () => {
    const { router, result: params } = await withRouter('/list', useQueryParams)
    params.set({ game: '620' })
    await settled()
    await router.push('/list?sort=rarity')
    params.set({ page: '2' })
    await settled()
    expect(router.currentRoute.value.query).toEqual({ sort: 'rarity', page: '2' })
  })

  test('replace changes the current history entry', async () => {
    const { router, result: params } = await withRouter('/other', useQueryParams)
    await router.push('/list?page=9999')
    params.set({ page: '7' }, { replace: true })
    await settled()
    expect(router.currentRoute.value.fullPath).toBe('/list?page=7')

    router.back()
    await settled()
    expect(router.currentRoute.value.fullPath).toBe('/other')
  })

  test('a correction right after a change keeps the history entry of the change', async () => {
    const { router, result: params } = await withRouter('/list?page=3', useQueryParams)
    params.set({ game: '620' })
    params.set({ page: '1' }, { replace: true })
    await settled()
    expect(router.currentRoute.value.query).toEqual({ game: '620', page: '1' })

    router.back()
    await settled()
    expect(router.currentRoute.value.fullPath).toBe('/list?page=3')
  })
})
