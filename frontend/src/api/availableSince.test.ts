import { expect, test } from 'vitest'

import { inRequests, type AvailableSinceChanges } from '@/api/availableSince'

const VALUES = { available_since: '2020-05-01', name: '1.1', source: null }

test('what fits stays one request, even an empty one', () => {
  const changes: AvailableSinceChanges = { updates: [{ ...VALUES, achievements: ['a', 'b'] }], removed: ['c'] }

  expect(inRequests(changes)).toEqual([changes])
  expect(inRequests({ updates: [], removed: [] })).toEqual([{ updates: [], removed: [] }])
})

test('a large update is cut into parts with the same values, each below the limit', () => {
  const achievements = Array.from({ length: 40 }, (_, i) => `ACHIEVEMENT_Ü_${i}`)
  const parts = inRequests({ updates: [{ ...VALUES, achievements }], removed: ['x', 'y'] }, 300)

  expect(parts.length).toBeGreaterThan(2)
  expect(parts.flatMap((part) => part.updates.flatMap((update) => update.achievements))).toEqual(achievements)
  expect(parts.flatMap((part) => part.removed)).toEqual(['x', 'y'])
  for (const part of parts) {
    expect(part.updates.every((update) => update.name === '1.1' && update.achievements.length > 0)).toBe(true)
    expect(new TextEncoder().encode(JSON.stringify(part)).length).toBeLessThanOrEqual(300 + '{"updates":[],"removed":[]}'.length)
  }
})
