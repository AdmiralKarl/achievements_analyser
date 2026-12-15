import { describe, expect, test } from 'vitest'

import {
  activityFigures,
  allYearsFields,
  dateOf,
  dayLevel,
  fixedWeekBounds,
  fixedWeekOf,
  isDay,
  monthColumns,
  samePick,
  shareLevel,
  today,
  unlocksPerYear,
  weekdayOf,
  yearFields,
  WEEKS,
} from '@/activityCalendar'

const days = (counts: Record<string, number>) => Object.entries(counts).map(([day, count]) => ({ day, count }))

describe('days', () => {
  test.each(['2026-12-03', '2024-02-29'])('%s exists', (text) => {
    expect(isDay(text)).toBe(true)
  })

  test.each(['2026-02-29', '2026-13-01', '2026-12-3', '2026-12-03T00:00:00Z', 'yesterday', ''])('%j does not', (text) => {
    expect(isDay(text)).toBe(false)
  })

  test('today is the date where the browser is, not in UTC', () => {
    const justAfterMidnight = new Date('2026-12-02T23:30:00Z')
    expect(today(0, justAfterMidnight)).toBe('2026-12-03')
    expect(today(-3, justAfterMidnight)).toBe('2026-11-30')
  })

  test('the week begins on Monday', () => {
    expect(weekdayOf(dateOf('2026-11-30'))).toBe(1)
    expect(weekdayOf(dateOf('2026-12-06'))).toBe(7)
  })
})

describe('fixed weeks', () => {
  test.each([
    ['2026-01-01', 1],
    ['2026-01-07', 1],
    ['2026-01-08', 2],
    ['2026-12-22', 51],
    ['2026-12-23', 52],
    ['2026-12-31', 52],
    ['2024-12-31', 52],
  ])('%s is in week %i', (day, week) => {
    expect(fixedWeekOf(dateOf(day))).toBe(week)
  })

  test('a date is in the same week with and without February 29', () => {
    expect(fixedWeekOf(dateOf('2023-03-01'))).toBe(fixedWeekOf(dateOf('2024-03-01')))
    expect(fixedWeekOf(dateOf('2023-10-15'))).toBe(fixedWeekOf(dateOf('2024-10-15')))
  })

  test('the bounds of a week are in it, the days around them are not', () => {
    expect(fixedWeekBounds(1)).toEqual({ first: '2024-01-01', last: '2024-01-07' })
    expect(fixedWeekBounds(WEEKS)).toEqual({ first: '2024-12-23', last: '2024-12-31' })
    for (let week = 1; week <= WEEKS; week++) {
      const { first, last } = fixedWeekBounds(week)
      expect([fixedWeekOf(dateOf(first)), fixedWeekOf(dateOf(last))]).toEqual([week, week])
      if (week > 1) expect(fixedWeekBounds(week - 1).last < first).toBe(true)
    }
  })
})

test('levels of the colors', () => {
  expect([0, 1, 2, 4, 5, 9, 10, 24, 25, 1000].map((count) => dayLevel(count))).toEqual([0, 1, 2, 2, 3, 3, 4, 4, 5, 5])
  expect([0, 0.01, 0.1, 0.11, 0.25, 0.4, 0.6, 0.61, 1].map(shareLevel)).toEqual([0, 1, 1, 2, 2, 3, 4, 5, 5])
})

test('the same choice', () => {
  expect(samePick({ day: '2026-12-03' }, { day: '2026-12-03' })).toBe(true)
  expect(samePick({ week: 1, weekday: 2 }, { week: 1, weekday: 3 })).toBe(false)
  expect(samePick(null, { day: '2026-12-03' })).toBe(false)
  expect(samePick(null, null)).toBe(true)
})

describe('the fields of a year', () => {
  // January 1, 2026 is a Thursday
  const fields = yearFields(days({ '2025-12-31': 9, '2026-01-01': 3, '2026-12-03': 30 }), 2026, '2026-12-03')
  const field = (day: string) => fields.find((entry) => entry.day === day)

  test('every day has one', () => {
    expect(fields).toHaveLength(365)
    expect(yearFields([], 2024, '2026-12-03')).toHaveLength(366)
  })

  test('columns are weeks from Monday to Sunday', () => {
    expect(field('2026-01-01')).toMatchObject({ column: 0, row: 3 })
    expect(field('2026-01-04')).toMatchObject({ column: 0, row: 6 })
    expect(field('2026-01-05')).toMatchObject({ column: 1, row: 0 })
    expect(field('2026-12-31')).toMatchObject({ column: 52, row: 3 })
  })

  test('unlocks of the day, and which days are still to come', () => {
    expect(field('2026-01-01')).toMatchObject({ count: 3, level: 2, future: false, pick: { day: '2026-01-01' } })
    expect(field('2026-01-02')).toMatchObject({ count: 0, level: 0 })
    expect(field('2026-12-03')).toMatchObject({ count: 30, level: 5, future: false })
    expect(field('2026-12-04')).toMatchObject({ future: true })
  })
})

describe('the fields of all years', () => {
  const field = (fields: ReturnType<typeof allYearsFields>, week: number, weekday: number) =>
    fields.find((entry) => entry.week === week && entry.weekday === weekday)

  test('one per weekday and fixed week', () => {
    const fields = allYearsFields([], '2026-12-03')
    expect(fields).toHaveLength(WEEKS * 7)
    expect(fields.every(({ years, level, count }) => years === 0 && level === 0 && count === 0)).toBe(true)
  })

  test('in how many of the years there was an unlock', () => {
    // Mondays of week 1: 2024-01-01, 2025-01-06, 2026-01-05
    const fields = allYearsFields(days({ '2024-01-01': 2, '2026-01-05': 5 }), '2026-12-03')
    expect(field(fields, 1, 1)).toMatchObject({ column: 0, row: 0, count: 7, activeYears: 2, years: 3, level: 5 })
    expect(field(fields, 1, 2)).toMatchObject({ count: 0, activeYears: 0, years: 3, level: 0 })
  })

  test('only days from the first unlock until today count', () => {
    // 2025-12-01 and 2026-11-30 are Mondays in week 48
    const fields = allYearsFields(days({ '2025-12-02': 1 }), '2026-12-03')
    expect(field(fields, 48, 1)).toMatchObject({ years: 1 })
    // Week 50 of 2026 is still to come
    expect(field(fields, 50, 1)).toMatchObject({ years: 1 })
  })

  test('two days of the last week in one year are one active year', () => {
    // 2024-12-23 and 2024-12-30 are Mondays; week 52 has nine days in a leap year
    const fields = allYearsFields(days({ '2024-12-23': 1, '2024-12-30': 1 }), '2024-12-31')
    expect(field(fields, 52, 1)).toMatchObject({ count: 2, activeYears: 1, years: 1 })
  })

  test('an unlock after "now" counts, the browser’s clock may be wrong', () => {
    const fields = allYearsFields(days({ '2026-12-07': 1 }), '2026-12-03')
    expect(field(fields, 49, 1)).toMatchObject({ count: 1, activeYears: 1, years: 1 })
  })
})

test('the months begin at the first column that starts in them', () => {
  expect(monthColumns(null).map(({ column }) => column)).toEqual([0, 5, 9, 13, 18, 22, 26, 31, 35, 40, 44, 48])
  // January 2026 begins on a Thursday: the column of February 1 (a Sunday) starts in January
  expect(monthColumns(2026).slice(0, 3)).toEqual([
    { month: '2026-01-01', column: 1 },
    { month: '2026-02-01', column: 5 },
    { month: '2026-03-01', column: 9 },
  ])
})

describe('unlocks per year', () => {
  test('a year without any is there too, until now', () => {
    expect(unlocksPerYear(days({ '2023-05-01': 2, '2023-06-01': 1, '2025-01-01': 4 }), '2026-12-03')).toEqual([
      { year: 2023, count: 3 },
      { year: 2024, count: 0 },
      { year: 2025, count: 4 },
      { year: 2026, count: 0 },
    ])
  })

  test('nothing unlocked, no years', () => {
    expect(unlocksPerYear([], '2026-12-03')).toEqual([])
  })
})

describe('key figures', () => {
  const unlocks = days({ '2025-12-30': 1, '2025-12-31': 4, '2026-01-01': 4, '2026-01-03': 2 })

  test('of all years: the earliest best day, runs across the turn of the year', () => {
    expect(activityFigures(unlocks, null)).toEqual({
      unlocks: 11,
      activeDays: 4,
      best: { day: '2025-12-31', count: 4 },
      streak: { days: 3, last: '2026-01-01' },
    })
  })

  test('of one year: a run is cut at the turn of the year', () => {
    expect(activityFigures(unlocks, 2026)).toEqual({
      unlocks: 6,
      activeDays: 2,
      best: { day: '2026-01-01', count: 4 },
      streak: { days: 1, last: '2026-01-01' },
    })
  })

  test('summer time does not cut a run', () => {
    expect(activityFigures(days({ '2026-03-28': 1, '2026-03-29': 1, '2026-03-30': 1 }), null).streak?.days).toBe(3)
  })

  test('nothing unlocked', () => {
    expect(activityFigures([], null)).toEqual({ unlocks: 0, activeDays: 0, best: null, streak: null })
  })
})
