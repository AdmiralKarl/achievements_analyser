import { beforeEach, expect, test } from 'vitest'

import type { CompletionGame } from '@/api/types'
import { useCompletionTexts } from '@/composables/useCompletionTexts'
import { i18n } from '@/i18n'

const game = (appId: number, name: string | null, added: CompletionGame['added'] = []): CompletionGame => ({
  app_id: appId,
  name,
  undated_achievements: 0,
  undated_unlocks: 0,
  added,
})
const DAY = '2026-12-01'
const GAMES = [game(1, 'Portal 2', [{ day: DAY, name: 'Peer Review' }]), game(2, 'Fez'), game(3, null)]
const { reasonText, changeTexts } = useCompletionTexts(() => GAMES)

beforeEach(() => {
  i18n.global.locale.value = 'de'
})

test.each([
  ['wegen Portal 2', [10]],
  ['wegen Portal 2 und Fez', [10, 5]],
  ['vor allem wegen Portal 2 und Fez', [10, 5, 1]],
  ['verteilt auf 5 Spiele, am meisten Portal 2 und Fez', [2, 2, 2, 2, 2]],
])('the reason reads “%s”', (text, shares) => {
  expect(reasonText(shares.map((off, index) => ({ appId: index + 1, off })))).toBe(text)
})

test('a game without a name is called by its id', () => {
  expect(reasonText([{ appId: 3, off: 1 }])).toBe('wegen App 3')
})

const NOTHING = { appId: 1, started: false, unlocked: 0, undated: 0, added: 0 }

test.each([
  ['the first unlock', { started: true, unlocked: 1 }, ['Portal 2: neu angefangen', 'Portal 2: 1 freigeschaltet']],
  ['unlocks without a date', { unlocked: 3, undated: 3 }, ['Portal 2: 3 freigeschaltet, ohne Datum']],
  ['some of them', { unlocked: 3, undated: 1 }, ['Portal 2: 3 freigeschaltet, davon 1 ohne Datum']],
  ['new achievements and what they came with', { added: 2 }, ['Portal 2: 2 neue Erfolge (Peer Review)']],
])('says what changed: %s', (_, change, texts) => {
  expect(changeTexts({ ...NOTHING, ...change }, DAY)).toEqual(texts)
})

test('new achievements that came on their own', () => {
  expect(changeTexts({ ...NOTHING, added: 1 }, '2026-12-02')).toEqual(['Portal 2: 1 neuer Erfolg'])
})
