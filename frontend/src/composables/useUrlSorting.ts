import { watch } from 'vue'

import { useQueryParams } from '@/composables/useQueryParams'
import { useSorting, type Sorting, type SortingOptions } from '@/composables/useSorting'

/**
 * useSorting with its state in the URL as ?sort=, so a link or the back button shows the same order. The URL leads:
 * only `sortBy` and `toggleDirection` write to it. The initial sorting is left out, and counts for an invalid value.
 * Another sorting begins with the first page (useUrlPage).
 */
export function useUrlSorting<K extends string>(options: SortingOptions<K>): Sorting<K> {
  const params = useQueryParams()
  const sorting = useSorting(options)
  const initial = sorting.param.value

  watch(
    () => params.get('sort'),
    (value) => {
      if (!sorting.setParam(value ?? initial)) sorting.setParam(initial)
    },
    { immediate: true },
  )

  function write(): void {
    params.set({ sort: sorting.param.value === initial ? undefined : sorting.param.value, page: undefined })
  }

  return {
    ...sorting,
    sortBy: (key) => {
      sorting.sortBy(key)
      write()
    },
    toggleDirection: () => {
      sorting.toggleDirection()
      write()
    },
  }
}
