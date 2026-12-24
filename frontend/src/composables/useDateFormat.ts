import { computed } from 'vue'

import { useI18n } from '@/i18n'

const DAY = 24 * 60 * 60
/** Units of the relative time with their seconds, the largest first */
const UNITS: [unit: Intl.RelativeTimeFormatUnit, seconds: number][] = [
  ['year', 365 * DAY],
  ['month', (365 * DAY) / 12],
  ['day', DAY],
  ['hour', 60 * 60],
  ['minute', 60],
  ['second', 1],
]

/**
 * Points in time (ISO 8601 from the API, docs/conventions.md §12) in the chosen language and the browser's time zone, and
 * calendar days ("2026-12-01"). A day has no time zone any more: it is read and shown as UTC, so it stays that day.
 */
export function useDateFormat() {
  const { locale } = useI18n()
  const relative = computed(() => new Intl.RelativeTimeFormat(locale.value, { numeric: 'always' }))
  const justNow = computed(() => new Intl.RelativeTimeFormat(locale.value, { numeric: 'auto' }).format(0, 'second'))
  const dateTime = computed(() => new Intl.DateTimeFormat(locale.value, { dateStyle: 'medium', timeStyle: 'short' }))
  const date = computed(() => new Intl.DateTimeFormat(locale.value, { dateStyle: 'medium' }))
  const time = computed(() => new Intl.DateTimeFormat(locale.value, { timeStyle: 'short' }))
  const clock = computed(() => new Intl.DateTimeFormat(locale.value, { timeStyle: 'medium' }))
  const day = (options: Intl.DateTimeFormatOptions) => {
    const format = computed(() => new Intl.DateTimeFormat(locale.value, { ...options, timeZone: 'UTC' }))
    return (value: string) => format.value.format(new Date(value))
  }
  return {
    /**
     * "vor 3 Stunden", "3 days ago", "jetzt": in the largest unit that is full, rounded down. Always with a number:
     * "gestern" or "letzten Monat" would mean the calendar, which 40 hours or 34 days ago need not match.
     */
    formatRelative: (iso: string, now: number = Date.now()) => {
      const seconds = (new Date(iso).getTime() - now) / 1000
      const step = UNITS.find(([, size]) => Math.abs(seconds) >= size)
      if (step === undefined) return justNow.value
      const [unit, size] = step
      return relative.value.format(Math.trunc(seconds / size), unit)
    },
    /** "26.11.2026, 14:30" */
    formatDateTime: (iso: string) => dateTime.value.format(new Date(iso)),
    /** "26.11.2026" */
    formatDate: (iso: string) => date.value.format(new Date(iso)),
    /** "14:30" */
    formatTime: (iso: string) => time.value.format(new Date(iso)),
    /** "14:30:05", e.g. when a page that refreshes itself was loaded */
    formatClock: (iso: string) => clock.value.format(new Date(iso)),
    /** A day: "26.11.2026" */
    formatDay: day({ dateStyle: 'medium' }),
    /** A day: "Donnerstag, 26. November 2026" */
    formatLongDay: day({ dateStyle: 'full' }),
    /** A day: "26. November 2026" */
    formatWrittenDay: day({ dateStyle: 'long' }),
    /** A day: "26.11.26" */
    formatShortDay: day({ dateStyle: 'short' }),
    /** A day: "26. November" */
    formatDayOfYear: day({ day: 'numeric', month: 'long' }),
    /** A day: "26. Nov." */
    formatShortDayOfYear: day({ day: 'numeric', month: 'short' }),
    /** A day: "Nov. 2026" */
    formatMonthOfYear: day({ month: 'short', year: 'numeric' }),
    /** A day: "Nov" */
    formatMonth: day({ month: 'short' }),
    /** A day: "Do" */
    formatWeekday: day({ weekday: 'short' }),
  }
}
