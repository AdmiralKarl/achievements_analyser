import { expect, test } from 'vitest'

import { choiceOfGroup, choiceOfMembers, filteredApiPath, groupApiPath, groupRoute } from '@/groupChoice'

test('a stored group is named in the path', () => {
  const group = choiceOfGroup(3)
  expect(groupApiPath(group)).toBe('/api/groups/3')
  expect(groupApiPath(group, 'games', { lang: 'german' })).toBe('/api/groups/3/games?lang=german')
  expect(filteredApiPath('/api/stats/accounts/progress', group)).toBe('/api/stats/accounts/progress?group=3')
  expect(groupRoute(group)).toEqual({ name: 'group-overview', params: { id: '3' } })
})

test('an analysis without a choice is about all players', () => {
  expect(filteredApiPath('/api/stats/accounts/progress', null)).toBe('/api/stats/accounts/progress')
})

test('a comparison has the same analyses, its members are in the query', () => {
  const comparison = choiceOfMembers([7, 8])
  expect(groupApiPath(comparison)).toBe('/api/groups/compare?members=7%2C8')
  expect(groupApiPath(comparison, 'games', { lang: 'german' })).toBe('/api/groups/compare/games?members=7%2C8&lang=german')
  expect(filteredApiPath('/api/stats/accounts/progress', comparison)).toBe('/api/stats/accounts/progress?members=7%2C8')
  expect(groupRoute(comparison, 'games')).toEqual({ name: 'comparison-games', query: { members: '7,8' } })
})
