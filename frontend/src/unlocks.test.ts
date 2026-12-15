import { expect, test } from 'vitest'

import { hasUnlocked } from '@/unlocks'

test('only what is in the answer counts, also for names every object has', () => {
  const unlocks = { WIN: '2025-01-02T00:00:00Z', toString: null }
  expect(['WIN', 'toString', 'constructor', 'LOSE'].map((name) => hasUnlocked(unlocks, name))).toEqual([true, true, false, false])
  expect(hasUnlocked(null, 'WIN')).toBe(false)
})
