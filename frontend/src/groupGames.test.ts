import { expect, test } from 'vitest'

import { jointProgress } from '@/groupGames'

const members = (...unlocked: (number | null)[]) => unlocked.map((count, index) => ({ account_id: index + 1, unlocked: count }))

test('together the members can have more than the best of them', () => {
  expect(jointProgress({ achievements: 20, unlocked: 15, members: members(10, 5, 0) })).toEqual({ joint: 0.75, best: 0.5 })
})

test('a member whose achievements are unknown does not count', () => {
  expect(jointProgress({ achievements: 20, unlocked: 5, members: members(5, null) })).toEqual({ joint: 0.25, best: 0.25 })
})

test('unknown for everyone is not the same as nothing', () => {
  expect(jointProgress({ achievements: 20, unlocked: null, members: members(null, null) })).toBeNull()
  expect(jointProgress({ achievements: 20, unlocked: 0, members: members(0, null) })).toEqual({ joint: 0, best: 0 })
})
