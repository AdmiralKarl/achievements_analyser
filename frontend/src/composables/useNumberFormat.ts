import { computed } from 'vue'

import { useI18n } from '@/i18n'

/**
 * Numbers in the format of the chosen language, e.g. 1.234 (German) or 1,234 (English).
 *
 * Percentages come in four kinds (decided 2026-12-01, Nachbesserungen vor T9):
 * - `formatShare`: rates we compute ourselves (progress, completion, averages), always two decimals.
 * - `formatRoundedShare`: the same without decimals, for narrow cells. Never 0 % or 100 % for something in between.
 * - `formatSteamPercent`: Steam's unlock rate of an achievement, at most one decimal, as Steam sends it.
 * - `formatAxisPercent`: ticks on a chart axis, no decimals unless the ticks are finer than 1 % (then up to two).
 */
export function useNumberFormat() {
  const { locale } = useI18n()
  const integer = computed(() => new Intl.NumberFormat(locale.value))
  const share = computed(
    () => new Intl.NumberFormat(locale.value, { style: 'percent', minimumFractionDigits: 2, maximumFractionDigits: 2 }),
  )
  const rounded = computed(() => new Intl.NumberFormat(locale.value, { style: 'percent', maximumFractionDigits: 0 }))
  const average = computed(() => new Intl.NumberFormat(locale.value, { minimumFractionDigits: 1, maximumFractionDigits: 1 }))
  const steam = computed(() => new Intl.NumberFormat(locale.value, { style: 'percent', maximumFractionDigits: 1 }))
  const axis = computed(() => new Intl.NumberFormat(locale.value, { style: 'percent', maximumFractionDigits: 2 }))
  const hours = computed(() => new Intl.NumberFormat(locale.value, { style: 'unit', unit: 'hour', maximumFractionDigits: 1 }))
  const minutes = computed(() => new Intl.NumberFormat(locale.value, { style: 'unit', unit: 'minute' }))
  return {
    /** 1234 → "1.234" */
    formatNumber: (value: number) => integer.value.format(value),
    /** A mean number of things, one decimal: 2.4567 → "2,5" */
    formatAverage: (value: number) => average.value.format(value),
    /** Our own rate, 0 to 1: 0.1103 → "11,03 %", 1 → "100,00 %" */
    formatShare: (value: number) => share.value.format(value),
    /** Our own rate, 0 to 1, in whole percents: 0.1103 → "11 %", 0.001 → "1 %", 0.999 → "99 %" */
    formatRoundedShare: (value: number) => rounded.value.format(value <= 0 || value >= 1 ? value : Math.min(0.99, Math.max(0.01, value))),
    /** Steam's rate of an achievement, 0 to 100: 61.5 → "61,5 %", 50 → "50 %" */
    formatSteamPercent: (value: number) => steam.value.format(value / 100),
    /** Axis tick, 0 to 1: 0.2 → "20 %"; finer ticks keep their decimals (0.005 → "0,5 %", 0.0005 → "0,05 %"), so no two read the same */
    formatAxisPercent: (value: number) => axis.value.format(value),
    /** Play time: 45 → "45 Min.", 754 → "12,6 Std." */
    formatPlaytime: (totalMinutes: number) => (totalMinutes < 60 ? minutes.value.format(totalMinutes) : hours.value.format(totalMinutes / 60)),
  }
}
