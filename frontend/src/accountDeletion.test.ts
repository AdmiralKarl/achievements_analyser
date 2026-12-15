import { expect, test } from 'vitest'

import { leavesTooFew } from '@/accountDeletion'

test.each([
  [1, true],
  [2, true],
  [3, false],
])('a group of %i keeps too few players: %s', (members, tooFew) => {
  expect(leavesTooFew({ group_id: 1, name: 'Koop', members })).toBe(tooFew)
})
