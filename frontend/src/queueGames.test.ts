import { expect, test } from 'vitest'

import { gameSearchText } from '@/queueGames'

test.each([
  ['', null],
  ['  po ', null],
  [' por ', 'por'],
  ['10', '10'],
  [' 7 ', '7'],
  ['ö'.repeat(120), 'ö'.repeat(100)],
])('%j is searched as %j', (typed, sent) => {
  expect(gameSearchText(typed)).toBe(sent)
})
