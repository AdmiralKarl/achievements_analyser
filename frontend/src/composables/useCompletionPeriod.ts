import { computed } from 'vue'

import { isWhole, periodBetween, periodOf, RANGES, type Period, type Range } from '@/completionHistory'
import { useQueryParams } from '@/composables/useQueryParams'

export const HISTORY_VALUES = ['completion', 'change'] as const
/** The completion itself or how it changed since the beginning of the period */
export type HistoryValue = (typeof HISTORY_VALUES)[number]

/**
 * What a completion history shows, kept in the URL: range=1y, or from=2025-01-01&to=2025-06-30 for a period that was
 * drawn, and show=change (only if `withChange`). Values that make no sense count as missing.
 *
 * Changes are never shown over the whole time: since the beginning they would be nearly the completion again.
 */
export function useCompletionPeriod(whole: () => Period, withChange: () => boolean) {
  const params = useQueryParams()

  const isPart = (range: Range): boolean => !isWhole(periodOf(range, whole()), whole())
  /** For changes instead of the whole time; undefined if the history is too short for them */
  const longestShort = computed(() => (['1y', '90d'] as const).find(isPart))
  const canShowChange = computed(() => withChange() && longestShort.value !== undefined)

  const value = computed<HistoryValue>({
    get: () => (canShowChange.value ? params.getChoice('show', { choices: HISTORY_VALUES, fallback: 'completion' }) : 'completion'),
    set: (chosen) => {
      if (chosen === 'completion') params.set({ show: undefined })
      else if (isWhole(period.value, whole())) params.set({ show: chosen, range: longestShort.value, from: undefined, to: undefined })
      else params.set({ show: chosen })
    },
  })
  const isAllowed = (range: Range): boolean => value.value === 'completion' || isPart(range)

  const drawn = computed(() => {
    const chosen = periodBetween(params.get('from'), params.get('to'), whole())
    return chosen !== null && value.value === 'change' && isWhole(chosen, whole()) ? null : chosen
  })
  /** null if the period was drawn */
  const range = computed<Range | null>({
    get: () => {
      if (drawn.value) return null
      const chosen = params.getChoice('range', { choices: RANGES, fallback: 'all' })
      return isAllowed(chosen) ? chosen : (longestShort.value ?? 'all')
    },
    set: (chosen) => params.set({ range: chosen === null || chosen === 'all' ? undefined : chosen, from: undefined, to: undefined }),
  })
  const period = computed<Period>({
    get: () => drawn.value ?? periodOf(range.value ?? 'all', whole()),
    set: (chosen) => {
      if (isWhole(chosen, whole())) range.value = 'all'
      else params.set({ range: undefined, from: chosen.from, to: chosen.to })
    },
  })

  return { period, range, isAllowed, value, canShowChange }
}
