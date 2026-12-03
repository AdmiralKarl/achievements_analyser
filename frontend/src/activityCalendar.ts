/**
 * What the activity calendar of a profile (T10, ActivityCalendar.vue) computes from the number of unlocks per day: the
 * fields of one year or of all years together, the years and the key figures. No Vue and no texts in here.
 *
 * A day is a calendar date as the API sends it ("2026-12-01"), formed by the database in the browser's time zone. Here
 * it only ever becomes midnight UTC: there every day has 24 hours, whatever summer time does where the browser is.
 */
import { bisectLeft, group, scaleThreshold, sum, utcDay, utcMonday, utcYear } from 'd3'

import type { DayCount } from '@/api/types'

/** "2026-12-01" */
export type Day = string

const MS_PER_DAY = 24 * 60 * 60 * 1000
/** Weeks are laid out in a leap year, so that a date is in the same week in every year */
const LEAP_YEAR = 2024
export const WEEKS = 52
export const WEEKDAYS = [1, 2, 3, 4, 5, 6, 7] as const
/** 1 (Monday) to 7 (Sunday) */
export type Weekday = (typeof WEEKDAYS)[number]

/** The name the API needs to form the same days as this browser */
export const browserTimeZone = (): string => Intl.DateTimeFormat().resolvedOptions().timeZone

export const dateOf = (day: Day): Date => new Date(`${day}T00:00:00Z`)
export const dayOf = (date: Date): Day => date.toISOString().slice(0, 10)
export const yearOf = (day: Day): number => Number(day.slice(0, 4))
/** 1 (Monday) to 7 (Sunday) */
export const weekdayOf = (date: Date): number => ((date.getUTCDay() + 6) % 7) + 1

/** Whether a text (from the URL) is a date that exists */
export function isDay(text: string): boolean {
  if (!/^\d{4}-\d\d-\d\d$/.test(text)) return false
  const date = dateOf(text)
  return !Number.isNaN(date.getTime()) && dayOf(date) === text
}

/** Today (or `offset` days from it) where the browser is */
export function today(offset = 0, now = new Date()): Day {
  return dayOf(new Date(Date.UTC(now.getFullYear(), now.getMonth(), now.getDate() + offset)))
}

/**
 * The fixed week of a date, 1 to 52: week 1 begins on January 1 in every year, the last one is December 23 to 31. So
 * Christmas is always in the same week, unlike with ISO weeks. The API filters by the same weeks
 * (UnlockFeedRepository.fixed_week); whoever changes them has to change both.
 */
export function fixedWeekOf(date: Date): number {
  const inLeapYear = Date.UTC(LEAP_YEAR, date.getUTCMonth(), date.getUTCDate())
  return Math.min(WEEKS, Math.floor((inLeapYear - Date.UTC(LEAP_YEAR, 0, 1)) / MS_PER_DAY / 7) + 1)
}

/** First and last day of a fixed week, in a leap year: only month and day mean something */
export function fixedWeekBounds(week: number): { first: Day; last: Day } {
  const first = new Date(Date.UTC(LEAP_YEAR, 0, 1 + (week - 1) * 7))
  const last = week === WEEKS ? new Date(Date.UTC(LEAP_YEAR, 11, 31)) : utcDay.offset(first, 6)
  return { first: dayOf(first), last: dayOf(last) }
}

// --- What is chosen ---

export type CalendarPick = { day: Day } | { week: number; weekday: Weekday }

export const samePick = (a: CalendarPick | null, b: CalendarPick | null): boolean => JSON.stringify(a) === JSON.stringify(b)

// --- Colors: levels 0 (nothing) to 5 ---

/** Unlocks on a day: 1, 2–4, 5–9, 10–24, from 25 */
export const DAY_LEVEL_STARTS = [1, 2, 5, 10, 25]
/** Share of the years: up to 10, 25, 40 and 60 %, more */
export const SHARE_LEVEL_ENDS = [0.1, 0.25, 0.4, 0.6]

export const dayLevel = scaleThreshold().domain(DAY_LEVEL_STARTS).range([0, 1, 2, 3, 4, 5])
export const shareLevel = (share: number): number => bisectLeft([0, ...SHARE_LEVEL_ENDS], share)

// --- The fields ---

interface Field {
  /** From 0, left to right */
  column: number
  /** 0 (Monday) to 6 */
  row: number
  level: number
  /** Unlocks */
  count: number
  pick: CalendarPick
}
/** One day of one year */
export interface DayField extends Field {
  day: Day
  future: boolean
}
/** One weekday in a fixed week of all years */
export interface WeekdayField extends Field {
  week: number
  weekday: Weekday
  /** In how many years there was an unlock then, of those that had such a day */
  activeYears: number
  years: number
}

/** The days of a year, one column per week from Monday to Sunday */
export function yearFields(days: readonly DayCount[], year: number, now: Day): DayField[] {
  const counts = new Map(days.map(({ day, count }) => [day, count]))
  const start = new Date(Date.UTC(year, 0, 1))
  return utcDay.range(start, utcYear.offset(start, 1)).map((date) => {
    const day = dayOf(date)
    const count = counts.get(day) ?? 0
    return {
      column: utcMonday.count(utcMonday.floor(start), date),
      row: weekdayOf(date) - 1,
      level: dayLevel(count),
      count,
      pick: { day },
      day,
      future: day > now,
    }
  })
}

/**
 * All years in one: when in the year somebody is active. Only the days from the first unlock until today count, so
 * neither the years before nor the rest of the current one make it look less active.
 */
export function allYearsFields(days: readonly DayCount[], now: Day): WeekdayField[] {
  const counts = new Map(days.map(({ day, count }) => [day, count]))
  const first = days[0]?.day
  // The last unlock can be after "now" if the browser's clock is wrong
  const lastUnlock = days.at(-1)?.day ?? now
  const last = lastUnlock > now ? lastUnlock : now
  const counted = first === undefined ? [] : utcDay.range(dateOf(first), utcDay.offset(dateOf(last), 1))
  const datesOf = group(counted, fixedWeekOf, weekdayOf)
  return Array.from({ length: WEEKS }, (_, index) => index + 1).flatMap((week) =>
    WEEKDAYS.map((weekday) => {
      const dates = datesOf.get(week)?.get(weekday) ?? []
      const countOf = (date: Date) => counts.get(dayOf(date)) ?? 0
      const yearsOf = (some: Date[]) => new Set(some.map((date) => date.getUTCFullYear())).size
      const [years, activeYears] = [yearsOf(dates), yearsOf(dates.filter((date) => countOf(date) > 0))]
      return {
        column: week - 1,
        row: weekday - 1,
        level: shareLevel(years ? activeYears / years : 0),
        count: sum(dates, countOf),
        pick: { week, weekday },
        week,
        weekday,
        activeYears,
        years,
      }
    }),
  )
}

/** Where the names of the months go: the first column that begins in the month (`month`: any day of it) */
export function monthColumns(year: number | null): { month: Day; column: number }[] {
  return Array.from({ length: 12 }, (_, index) => {
    const month = new Date(Date.UTC(year ?? LEAP_YEAR, index, 1))
    const start = new Date(Date.UTC(year ?? LEAP_YEAR, 0, 1))
    // All years: the weeks begin on January 1, whatever weekday that is
    const offset = year === null ? 0 : weekdayOf(start) - 1
    return { month: dayOf(month), column: Math.ceil((utcDay.count(start, month) + offset) / 7) }
  })
}

// --- Years and key figures ---

/** Every year from the first unlock until now with its unlocks; a year without any is there too */
export function unlocksPerYear(days: readonly DayCount[], now: Day): { year: number; count: number }[] {
  const [first, last] = [days[0], days.at(-1)]
  if (first === undefined || last === undefined) return []
  const byYear = group(days, ({ day }) => yearOf(day))
  const [from, to] = [yearOf(first.day), Math.max(yearOf(now), yearOf(last.day))]
  return Array.from({ length: to - from + 1 }, (_, index) => {
    const year = from + index
    return { year, count: sum(byYear.get(year) ?? [], ({ count }) => count) }
  })
}

export interface ActivityFigures {
  unlocks: number
  activeDays: number
  /** The earliest of the days with the most unlocks */
  best: DayCount | null
  /** The earliest of the longest runs of days with at least one unlock each */
  streak: { days: number; last: Day } | null
}

/** Of one year or all (null); a run of days is cut at the turn of the year if only one year is looked at */
export function activityFigures(days: readonly DayCount[], year: number | null): ActivityFigures {
  let best: DayCount | null = null
  let streak: ActivityFigures['streak'] = null
  let run = 0
  let previous: Day | null = null
  const counted = year === null ? days : days.filter(({ day }) => yearOf(day) === year)
  for (const entry of counted) {
    if (best === null || entry.count > best.count) best = entry
    run = previous !== null && dayOf(utcDay.offset(dateOf(previous), 1)) === entry.day ? run + 1 : 1
    if (streak === null || run > streak.days) streak = { days: run, last: entry.day }
    previous = entry.day
  }
  return { unlocks: sum(counted, ({ count }) => count), activeDays: counted.length, best, streak }
}
