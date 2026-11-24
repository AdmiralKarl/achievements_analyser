import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

/** Numbers in the format of the chosen language, e.g. 1.234 (German) or 1,234 (English) */
export function useNumberFormat() {
  const { locale } = useI18n()
  const integer = computed(() => new Intl.NumberFormat(locale.value))
  const percent = computed(() => new Intl.NumberFormat(locale.value, { style: 'percent', maximumFractionDigits: 1 }))
  return {
    /** 1234 → "1.234" */
    formatNumber: (value: number) => integer.value.format(value),
    /** 0.123 → "12,3 %" */
    formatShare: (value: number) => percent.value.format(value),
  }
}
