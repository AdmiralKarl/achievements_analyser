import { afterEach, beforeEach, expect, test, vi } from 'vitest'

import { loadChosenGroup } from '@/composables/useChosenGroup'
import { settled, stubFetch, withRouter, type FakeRequest } from '@/testHelpers'

let requests: FakeRequest[]
beforeEach(() => {
  requests = stubFetch()
})
afterEach(() => {
  vi.unstubAllGlobals()
})

const open = (path: string) => withRouter(path, loadChosenGroup)
const group = (...ids: number[]) => ({ group_id: 3, name: 'Alice & Co.', members: ids.map((id) => ({ account_id: id })) })

test('without a group everyone is included and nothing is asked for', async () => {
  const { result: chosen } = await open('/list?player=7')
  expect(chosen.choice.value).toBeNull()
  expect(chosen.includes(7)).toBe(true)
  expect(requests).toEqual([])
})

test('only the members of the group are included, and nobody until they are known', async () => {
  const { result: chosen } = await open('/list?group=3')
  expect(chosen.choice.value).toEqual({ group: '3' })
  expect(requests[0]?.path).toBe('/api/groups/3')
  expect(chosen.includes(7)).toBe(false)
  await requests[0]?.answer(group(7, 8))
  expect(chosen.includes(7)).toBe(true)
  expect(chosen.includes(9)).toBe(false)
})

test('another choice takes the place of the one before, with the first page and without its player', async () => {
  const { router, result: chosen } = await open('/list?rare=1&group=3&player=7&page=4')
  await requests[0]?.answer(group(7, 8))
  chosen.choose({ members: '8,9' }, [{ account_id: 8 }, { account_id: 9 }])
  await settled()
  expect(router.currentRoute.value.query).toEqual({ rare: '1', members: '8,9' })
  // Not the members of the group before
  expect(chosen.group.value).toBeNull()
  expect(requests[1]?.path).toBe('/api/groups/compare?members=8%2C9')
})

test('a player the page is filtered by stays if they fit', async () => {
  const { router, result: chosen } = await open('/list?player=7')
  chosen.choose({ group: '3' }, [{ account_id: 7 }, { account_id: 8 }])
  await settled()
  expect(router.currentRoute.value.query).toEqual({ player: '7', group: '3' })
  chosen.choose(null)
  await settled()
  expect(router.currentRoute.value.query).toEqual({ player: '7' })
})
