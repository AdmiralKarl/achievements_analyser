import { expect, test } from 'vitest'

import { choiceOfGroup, choiceOfMembers, groupApiPath, groupRoute } from '@/groupChoice'

test('a stored group is named in the path', () => {
  const group = choiceOfGroup(3)
  expect(groupApiPath(group)).toBe('/api/groups/3')
  expect(groupApiPath(group, 'games', { lang: 'german' })).toBe('/api/groups/3/games?lang=german')
  expect(groupRoute(group)).toEqual({ name: 'group', params: { id: '3' } })
})

test('a comparison has the same analyses, its members are in the query', () => {
  const comparison = choiceOfMembers([7, 8])
  expect(groupApiPath(comparison)).toBe('/api/groups/compare?members=7%2C8')
  expect(groupApiPath(comparison, 'games', { lang: 'german' })).toBe('/api/groups/compare/games?members=7%2C8&lang=german')
  expect(groupRoute(comparison)).toEqual({ name: 'comparison', query: { members: '7,8' } })
})
