import { expect, test } from 'vitest'

import { safeNextPath } from '@/router/nextPath'

test.each(['/', '/games', '/players/76561198000000042/games?sort=name&page=2#top'])('own page: %s', (path) => {
  expect(safeNextPath(path)).toBe(path)
})

test.each([
  ['another site', 'https://evil.example'],
  ['another site without protocol', '//evil.example'],
  ['browsers read a backslash as a slash', '/\\evil.example'],
  ['script', 'javascript:alert(1)'],
  ['no leading slash', 'games'],
  ['empty', ''],
  ['missing', undefined],
  ['given twice', ['/games', '/players']],
  ['without value', null],
])('%s leads to the start page', (_, next) => {
  expect(safeNextPath(next)).toBe('/')
})
