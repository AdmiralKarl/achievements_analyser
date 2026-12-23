import { expect, test } from 'vitest'

import { arrange, cardsOf, countDates, datedAfter, datedBefore, dateInUse, dlcBefore, isOpen, knownDate, matchesSearch, unlockedTooEarly, type DatedList } from '@/achievementDates'
import type { DatedAchievement, DatedSet, GameAvailableSince, GameUpdate } from '@/api/types'

const BASE: DatedSet = { set_id: 0, name: '', dlc_app_id: null, dlc_release: null }
const STORM: DatedSet = { set_id: 1, name: 'Storm', dlc_app_id: 11, dlc_release: '2019-02-14' }
const FALL: DatedSet = { set_id: 2, name: 'Fall', dlc_app_id: 12, dlc_release: '2018-02-08' }
const PATCH: GameUpdate = { update_id: 7, available_since: '2017-03-01', name: '1.1', source: null }

const achievement = (api_name: string, set_id = 0, more: Partial<DatedAchievement> = {}): DatedAchievement => ({
  api_name,
  name: api_name.toUpperCase(),
  description: null,
  icon_url: '',
  set_id,
  update_id: null,
  first_seen: null,
  first_unlock: null,
  available_since: null,
  basis: null,
  undated: true,
  ...more,
})
const game = (achievements: DatedAchievement[], more: Partial<GameAvailableSince> = {}): DatedList =>
  arrange({ app_id: 1, name: 'Game', game_release: '2016-10-21', sets: [BASE, STORM, FALL], updates: [PATCH], achievements, ...more })
const at = (list: DatedList, name: string) => {
  const found = list.achievements.find((one) => one.api_name === name)
  if (found === undefined) throw new Error(name)
  return found
}
const names = (list: DatedList, gathered = false) => cardsOf(list.achievements, gathered).map((card) => card.achievements.map((one) => one.api_name).join(''))

test('base game achievements among those of a DLC get a card behind it and its date as a guess', () => {
  const list = game([achievement('a'), achievement('b', 2), achievement('c'), achievement('d', 2), achievement('e'), achievement('f', 1)])

  expect(list.ordered).toBe(true)
  expect(names(list)).toEqual(['a', 'bd', 'c', 'e', 'f'])
  expect(knownDate(at(list, 'c'))).toEqual({ date: '2018-02-08', basis: 'with_dlc' })
  expect(knownDate(at(list, 'd'))).toEqual({ date: '2018-02-08', basis: 'dlc_release' })
  expect(isOpen(at(list, 'e'))).toBe(true)
  expect(list.achievements.map((one) => one.index)).toEqual([0, 1, 2, 3, 4, 5])
})

test('a DLC at two places, or DLCs not in the order of their release, make one card per set without guesses', () => {
  const scattered = game([achievement('a', 2), achievement('b', 1), achievement('c', 2), achievement('d')])
  const descending = game([achievement('a', 1), achievement('b', 2)])

  expect(scattered.ordered).toBe(false)
  expect(names(scattered)).toEqual(['d', 'b', 'ac'])
  expect(knownDate(at(scattered, 'd'))).toBeNull()
  expect(datedBefore(at(scattered, 'd'), scattered)).toBeNull()
  expect(descending.ordered).toBe(false)
})

test('a DLC without a release date is no landmark', () => {
  const list = game([achievement('a'), achievement('b', 3), achievement('c')], { sets: [BASE, { ...STORM, set_id: 3, dlc_release: null }] })

  expect(list.ordered).toBe(true)
  expect(names(list)).toEqual(['a', 'b', 'c'])
  expect(isOpen(at(list, 'b'))).toBe(true)
})

test('an update splits a card; gathered, its parts are one again', () => {
  const list = game([achievement('a'), achievement('b', 0, { update_id: 7 }), achievement('c'), achievement('d', 0, { update_id: 7 })])

  expect(names(list)).toEqual(['a', 'b', 'c', 'd'])
  expect(names(list, true)).toEqual(['ac', 'bd'])
  expect(countDates(list.achievements)).toEqual({ entered: 2, estimated: 0, open: 2 })
})

test('an earlier unlock corrects an estimate but only marks an entered date', () => {
  const unlocked = { first_unlock: '2016-12-24' }
  const list = game([achievement('a', 0, unlocked), achievement('b', 2, unlocked), achievement('c', 0, { ...unlocked, update_id: 7 })])

  expect(dateInUse(at(list, 'a'), '2016-10-21')).toEqual({ date: '2016-10-21', basis: 'game_release' })
  expect(dateInUse(at(list, 'a'), null)).toEqual({ date: '2016-12-24', basis: 'first_unlock' })
  expect(dateInUse(at(list, 'b'), '2016-10-21')).toEqual({ date: '2016-12-24', basis: 'first_unlock' })
  expect(dateInUse(at(list, 'c'), '2016-10-21')).toEqual({ date: '2017-03-01', basis: 'entered' })
  expect(unlockedTooEarly(at(list, 'c'))).toBe(true)
  expect(unlockedTooEarly(at(list, 'b'))).toBe(false)
})

test('hints: the dated ones around it in Steam\'s list, and the DLC before a card of the base game', () => {
  const list = game([achievement('a', 0, { update_id: 7 }), achievement('b'), achievement('c', 2), achievement('d'), achievement('e', 1)])
  const cards = cardsOf(list.achievements, false)

  expect(datedBefore(at(list, 'b'), list)?.api_name).toBe('a')
  expect(datedAfter(at(list, 'b'), list)?.api_name).toBe('c')
  expect(datedBefore(at(list, 'd'), list)?.api_name).toBe('c')
  expect(datedAfter(at(list, 'e'), list)).toBeNull()
  expect(cards.map((card) => dlcBefore(card, list)?.name ?? null)).toEqual([null, null, null, 'Fall', null])
})

test('the search looks for the exact text in name and description', () => {
  const found = achievement('x', 0, { name: 'Mondlicht', description: 'Besiege den Boss' })

  expect(matchesSearch(found, ' mond ')).toBe(true)
  expect(matchesSearch(found, 'BOSS')).toBe(true)
  expect(matchesSearch(found, 'mund')).toBe(false)
})
