import { computed, ref, watch, type WritableComputedRef } from 'vue'

import { useQueryParams } from '@/composables/useQueryParams'

/**
 * The text of a search field, kept in the URL as ?q= without the spaces around it. Another text begins with
 * the first page (useUrlPage). Typing changes the current history
 * entry: with one entry per letter, "back" would delete the word letter by letter.
 */
export function useUrlSearch(): WritableComputedRef<string> {
  const params = useQueryParams()
  const inUrl = () => params.get('q') ?? ''
  const text = ref(inUrl())

  // Only for changes from outside (back, a link): the field keeps the space just typed, which the URL does not have
  watch(inUrl, (value) => {
    if (value !== text.value.trim()) text.value = value
  })

  return computed({
    get: () => text.value,
    set: (value) => {
      text.value = value
      params.set({ q: value.trim() || undefined, page: undefined }, { replace: true })
    },
  })
}
