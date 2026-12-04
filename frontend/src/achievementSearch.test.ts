import { expect, test } from 'vitest'

import { nameRanges, rangesOf, searchText } from '@/achievementSearch'

test.each([
  ['', null],
  ['po', null],
  [' po ', null],
  ['a  b', 'a b'],
  ['  golden   dragon ', 'golden dragon'],
  // Two characters, though three units of a JavaScript string
  ['🐉a', null],
  ['🐉ab', '🐉ab'],
])('searchText(%j) is %j', (typed, expected) => {
  expect(searchText(typed)).toBe(expected)
})

test('searchText cuts off what the server would refuse', () => {
  expect(searchText('a'.repeat(150))).toBe('a'.repeat(100))
  expect(searchText(`${'a'.repeat(99)} b`)).toBe('a'.repeat(99))
})

test('rangesOf finds every place, whatever the case', () => {
  expect(rangesOf('Portal, portal', 'PORTAL')).toEqual([[0, 5], [8, 13]])
  expect(rangesOf('Portal', 'x')).toEqual([])
  expect(rangesOf('Portal', '')).toEqual([])
  expect(rangesOf('İstanbul', 'bul')).toEqual([])
})

test('nameRanges marks the text as typed, else its words', () => {
  expect(nameRanges('My Golden Dragon', 'golden dragon')).toEqual([[3, 15]])
  expect(nameRanges('Dragon, golden', 'golden dragon')).toEqual([[8, 13], [0, 5]])
  expect(nameRanges('Golden Dragn', 'golden dragon')).toEqual([[0, 5]])
  expect(nameRanges('Portal', 'protal')).toEqual([])
})

test('nameRanges marks short words only at the beginning of a word', () => {
  expect(nameRanges('Place of an Ace', 'portal ace')).toEqual([[12, 14]])
})
