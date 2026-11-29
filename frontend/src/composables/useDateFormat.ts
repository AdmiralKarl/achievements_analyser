import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

/** Steps of the relative time: up to the limit (in seconds) the unit of the step is used */
const STEPS: [limit: number, unit: Intl.RelativeTimeFormatUnit, seconds: number][] = [
  [60, 'second', 1],
  [3600, 'minute', 60],
  [86400, 'hour', 3600],
  [30 * 86400, 'day', 86400],
  [365 * 86400, 'month', 30 * 86400],
  [Infinity, 'year', 365 * 86400],
]

/** Points in time (ISO 8601 from the API, CONVENTIONS.md §12) in the chosen language and the browser's time zone */
export function useDateFormat() {
  const { locale } = useI18n()
  const relative = computed(() => new Intl.RelativeTimeFormat(locale.value, { numeric: 'auto' }))
  const dateTime = computed(() => new Intl.DateTimeFormat(locale.value, { dateStyle: 'medium', timeStyle: 'short' }))
  const date = computed(() => new Intl.DateTimeFormat(locale.value, { dateStyle: 'medium' }))
  return {
    /** "vor 3 Stunden", "gestern", "3 days ago" */
    formatRelative: (iso: string, now: number = Date.now()) => {
      const seconds = (new Date(iso).getTime() - now) / 1000
      const [, unit, size] = STEPS.find(([limit]) => Math.abs(seconds) < limit) ?? STEPS[STEPS.length - 1]!
      return relative.value.format(Math.round(seconds / size), unit)
    },
    /** "26.11.2026, 14:30" */
    formatDateTime: (iso: string) => dateTime.value.format(new Date(iso)),
    /** "26.11.2026" */
    formatDate: (iso: string) => date.value.format(new Date(iso)),
  }
}
