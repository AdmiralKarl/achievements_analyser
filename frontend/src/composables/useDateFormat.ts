import { computed } from 'vue'

import { useI18n } from '@/i18n'

/** Steps of the relative time: up to the limit (in seconds) the unit of the step is used */
type Step = [limit: number, unit: Intl.RelativeTimeFormatUnit, seconds: number]
const STEPS: Step[] = [
  [60, 'second', 1],
  [3600, 'minute', 60],
  [86400, 'hour', 3600],
  [30 * 86400, 'day', 86400],
  [365 * 86400, 'month', 30 * 86400],
]
const YEARS: Step = [Infinity, 'year', 365 * 86400]

/**
 * Points in time (ISO 8601 from the API, CONVENTIONS.md §12) in the chosen language and the browser's time zone, and
 * calendar days ("2026-12-01", T10). A day has no time zone any more: it is read and shown as UTC, so it stays that day.
 */
export function useDateFormat() {
  const { locale } = useI18n()
  const relative = computed(() => new Intl.RelativeTimeFormat(locale.value, { numeric: 'auto' }))
  const dateTime = computed(() => new Intl.DateTimeFormat(locale.value, { dateStyle: 'medium', timeStyle: 'short' }))
  const date = computed(() => new Intl.DateTimeFormat(locale.value, { dateStyle: 'medium' }))
  const time = computed(() => new Intl.DateTimeFormat(locale.value, { timeStyle: 'short' }))
  const day = (options: Intl.DateTimeFormatOptions) => {
    const format = computed(() => new Intl.DateTimeFormat(locale.value, { ...options, timeZone: 'UTC' }))
    return (value: string) => format.value.format(new Date(value))
  }
  return {
    /** "vor 3 Stunden", "gestern", "3 days ago" */
    formatRelative: (iso: string, now: number = Date.now()) => {
      const seconds = (new Date(iso).getTime() - now) / 1000
      const [, unit, size] = STEPS.find(([limit]) => Math.abs(seconds) < limit) ?? YEARS
      return relative.value.format(Math.round(seconds / size), unit)
    },
    /** "26.11.2026, 14:30" */
    formatDateTime: (iso: string) => dateTime.value.format(new Date(iso)),
    /** "26.11.2026" */
    formatDate: (iso: string) => date.value.format(new Date(iso)),
    /** "14:30" */
    formatTime: (iso: string) => time.value.format(new Date(iso)),
    /** A day: "26.11.2026" */
    formatDay: day({ dateStyle: 'medium' }),
    /** A day: "Donnerstag, 26. November 2026" */
    formatLongDay: day({ dateStyle: 'full' }),
    /** A day: "26. November" */
    formatDayOfYear: day({ day: 'numeric', month: 'long' }),
    /** A day: "Nov" */
    formatMonth: day({ month: 'short' }),
    /** A day: "Do" */
    formatWeekday: day({ weekday: 'short' }),
  }
}
