import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

/** Numbers in the format of the chosen language, e.g. 1.234 (German) or 1,234 (English) */
export function useNumberFormat() {
  const { locale } = useI18n()
  const integer = computed(() => new Intl.NumberFormat(locale.value))
  const percent = computed(() => new Intl.NumberFormat(locale.value, { style: 'percent', maximumFractionDigits: 1 }))
  const hours = computed(() => new Intl.NumberFormat(locale.value, { style: 'unit', unit: 'hour', maximumFractionDigits: 1 }))
  const minutes = computed(() => new Intl.NumberFormat(locale.value, { style: 'unit', unit: 'minute' }))
  return {
    /** 1234 → "1.234" */
    formatNumber: (value: number) => integer.value.format(value),
    /** 0.123 → "12,3 %" */
    formatShare: (value: number) => percent.value.format(value),
    /** Play time: 45 → "45 Min.", 754 → "12,6 Std." */
    formatPlaytime: (totalMinutes: number) => (totalMinutes < 60 ? minutes.value.format(totalMinutes) : hours.value.format(totalMinutes / 60)),
  }
}
