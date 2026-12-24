import { expect, test } from 'vitest'

import { arrange } from '@/achievementDates'
import type { DatedAchievement, GameUpdate } from '@/api/types'
import { clickRange, confirming, doubtsAbout, nextOpen, rangeOf, removing, restoring, selectedOf, similarUpdate, suggestedChoice, targetsOf, togglePicks, valuesOf } from '@/updateSelection'

const FIRST: GameUpdate = { update_id: 1, available_since: '2020-05-01', name: '1.1', source: 'https://example.org/1' }
const SECOND: GameUpdate = { update_id: 2, available_since: '2021-05-01', name: null, source: null }

const achievement = (api_name: string, update_id: number | null = null, first_unlock: string | null = null): DatedAchievement => ({
  api_name,
  name: null,
  description: null,
  icon_url: '',
  set_id: 0,
  update_id,
  first_seen: null,
  first_unlock,
  available_since: null,
  basis: null,
  undated: update_id === null,
})
const LIST = arrange({
  app_id: 1,
  name: null,
  game_release: '2019-01-01',
  sets: [{ set_id: 0, name: '', dlc_app_id: null, dlc_release: null }],
  updates: [SECOND, FIRST],
  achievements: [achievement('a', 1), achievement('b', null, '2019-06-01'), achievement('c'), achievement('d', 2), achievement('e')],
})
const pick = (...names: string[]) => LIST.achievements.filter((one) => names.includes(one.api_name))
const picked = (...names: string[]) => ({ kind: 'picks' as const, names: new Set(names) })

test('two clicks in one card choose a range, in either direction; a third begins anew', () => {
  const first = clickRange(null, 'c', () => true)
  const second = clickRange(first, 'a', () => true)

  expect(selectedOf(first, LIST.achievements)).toEqual(pick('c'))
  expect(selectedOf(second, LIST.achievements)).toEqual(pick('a', 'b', 'c'))
  expect(clickRange(second, 'b', () => true)).toEqual(rangeOf('b', 'b', true))
})

test('a second click in another card begins anew and says so', () => {
  expect(clickRange(rangeOf('a', 'a', true), 'd', () => false)).toEqual({ ...rangeOf('d', 'd', true), restarted: true })
})

test('nothing is chosen when an end of the range is gone', () => {
  expect(selectedOf(rangeOf('a', 'gone'), LIST.achievements)).toEqual([])
})

test('picks: several at once are added, and taken away only if all are in', () => {
  const some = togglePicks(picked('a'), ['a', 'b'])

  expect(some).toEqual(picked('a', 'b'))
  expect(togglePicks(some, ['a', 'b'])).toBeNull()
})

test('entered ones are only changed when asked for or when nothing else is chosen', () => {
  expect(targetsOf(pick('a', 'b'), false)).toEqual(pick('b'))
  expect(targetsOf(pick('a', 'b'), true)).toEqual(pick('a', 'b'))
  expect(targetsOf(pick('a', 'd'), false)).toEqual(pick('a', 'd'))
})

test('the form proposes the update the chosen ones have', () => {
  expect(suggestedChoice(pick('b'))).toBe('new')
  expect(suggestedChoice(pick('a', 'b'))).toBe(1)
  expect(suggestedChoice(pick('a', 'd'))).toBe('undecided')
  expect(suggestedChoice(pick('a', 'b', 'd'))).toBe('new')
})

test('empty text is sent as null', () => {
  expect(valuesOf({ date: '2020-01-01', name: ' ', source: ' x ' })).toEqual({ available_since: '2020-01-01', name: null, source: 'x' })
})

test('a similar update has the day or the name', () => {
  const updates = [SECOND, FIRST]

  expect(similarUpdate({ date: '2020-05-01', name: '', source: '' }, updates)).toBe(FIRST)
  expect(similarUpdate({ date: '2020-05-01', name: '', source: '' }, updates, 1)).toBeNull()
  expect(similarUpdate({ date: '', name: '', source: '' }, updates)).toBeNull()
})

test('doubts: before the game, after an unlock, after a later one in the list', () => {
  const doubts = (date: string) => doubtsAbout(date, pick('b', 'c'), pick('b', 'c'), LIST)

  expect(doubts('2018-01-01')).toEqual({ gameRelease: '2019-01-01', later: null, unlockedEarlier: 0 })
  expect(doubts('2022-01-01')).toMatchObject({ gameRelease: null, later: { api_name: 'd' }, unlockedEarlier: 1 })
  expect(doubts('')).toEqual({ gameRelease: null, later: null, unlockedEarlier: 0 })
})

test('undoing brings back every former update and removes the rest', () => {
  expect(restoring(pick('a', 'b', 'd'))).toEqual({
    updates: [
      { available_since: '2020-05-01', name: '1.1', source: 'https://example.org/1', achievements: ['a'] },
      { available_since: '2021-05-01', name: null, source: null, achievements: ['d'] },
    ],
    removed: ['b'],
  })
  expect(removing(pick('a'))).toEqual({ updates: [], removed: ['a'] })
})

test('after saving it goes on right behind, only if that one is open', () => {
  expect(nextOpen(pick('b'), LIST)?.api_name).toBe('c')
  expect(nextOpen(pick('c'), LIST)).toBeNull()
  expect(nextOpen(pick('e'), LIST)).toBeNull()
})

test('confirmed estimates: a DLC and what the base game got with it are one update, open and entered ones are left out', () => {
  const list = arrange({
    app_id: 1,
    name: null,
    game_release: '2019-01-01',
    sets: [
      { set_id: 0, name: '', dlc_app_id: null, dlc_release: null },
      { set_id: 1, name: 'Space', dlc_app_id: 11, dlc_release: '2024-10-21' },
    ],
    updates: [FIRST],
    achievements: [
      achievement('open'),
      achievement('entered', 1),
      { ...achievement('seen'), first_seen: '2023-02-03' },
      { ...achievement('dlc1'), set_id: 1 },
      achievement('with'),
      { ...achievement('dlc2'), set_id: 1 },
    ],
  })

  expect(confirming(list.achievements, (basis) => basis)).toEqual({
    updates: [
      { available_since: '2023-02-03', name: null, source: 'first_seen', achievements: ['seen'] },
      { available_since: '2024-10-21', name: 'Space', source: 'dlc_release', achievements: ['dlc1', 'dlc2', 'with'] },
    ],
    removed: [],
  })
})
