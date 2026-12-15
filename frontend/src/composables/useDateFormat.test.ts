import { beforeEach, describe, expect, test } from 'vitest'

import { useDateFormat } from '@/composables/useDateFormat'
import { i18n } from '@/i18n'

const NOW = Date.parse('2026-12-03T12:00:00Z')
const MINUTE = 60
const HOUR = 60 * MINUTE
const DAY = 24 * HOUR

const format = useDateFormat()
const ago = (seconds: number): string => format.formatRelative(new Date(NOW - seconds * 1000).toISOString(), NOW)

beforeEach(() => {
  i18n.global.locale.value = 'de'
})

describe('formatRelative', () => {
  test.each([
    [0, 'jetzt'],
    [0.9, 'jetzt'],
    [1, 'vor 1 Sekunde'],
    [59.9, 'vor 59 Sekunden'],
    [MINUTE, 'vor 1 Minute'],
    [59.9 * MINUTE, 'vor 59 Minuten'],
    [HOUR, 'vor 1 Stunde'],
    [23.9 * HOUR, 'vor 23 Stunden'],
    [40 * HOUR, 'vor 1 Tag'],
    [30 * DAY, 'vor 30 Tagen'],
    [34 * DAY, 'vor 1 Monat'],
    [364 * DAY, 'vor 11 Monaten'],
    [365 * DAY, 'vor 1 Jahr'],
    [500 * DAY, 'vor 1 Jahr'],
    [800 * DAY, 'vor 2 Jahren'],
  ])('%d seconds ago: %s', (seconds, text) => {
    expect(ago(seconds)).toBe(text)
  })

  test('a browser clock that is slow makes it the future', () => {
    expect(ago(-90)).toBe('in 1 Minute')
  })

  test('follows the language', () => {
    i18n.global.locale.value = 'en'
    expect(ago(34 * DAY)).toBe('1 month ago')
    expect(ago(0)).toBe('now')
  })
})

test('points in time are shown in the browser’s time zone', () => {
  expect(format.formatDate('2026-12-03T23:30:00Z')).toBe('04.12.2026')
  expect(format.formatTime('2026-12-03T23:30:00Z')).toBe('00:30')
  expect(format.formatClock('2026-12-03T23:30:05Z')).toBe('00:30:05')
})

test('a day stays that day in every time zone', () => {
  expect(format.formatDay('2026-12-03')).toBe('03.12.2026')
  expect(format.formatLongDay('2026-12-03')).toBe('Donnerstag, 3. Dezember 2026')
  expect(format.formatWeekday('2026-12-03')).toBe('Do')
})
