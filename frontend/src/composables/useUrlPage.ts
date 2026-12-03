import { computed, toValue, type MaybeRefOrGetter, type Ref, type WritableComputedRef } from 'vue'

import { useNumberFormat } from '@/composables/useNumberFormat'
import { useQueryParams } from '@/composables/useQueryParams'
import { useI18n } from '@/i18n'

/** Rows per page of every list with pages */
export const PAGE_SIZE = 50

/** The first page is not in the URL */
export const pageParam = (page: number): string | undefined => (page === 1 ? undefined : String(page))

/**
 * The page of a list, kept in the URL as ?page=. The settings of the list begin again with the first page: useUrlSearch
 * and useUrlSorting see to that, others have to leave out `page` when they change.
 */
export function useUrlPage(
  /** Where to scroll to for another page; without it to the top of the window */
  top?: Readonly<Ref<HTMLElement | null>>,
): WritableComputedRef<number> {
  const params = useQueryParams()
  return computed({
    get: () => params.getPositive('page') ?? 1,
    set: (value) => {
      params.set({ page: pageParam(value) })
      if (top === undefined) window.scrollTo({ top: 0 })
      else top.value?.scrollIntoView()
    },
  })
}

/** For the line above a list, "page 2 of 7"; null if there is only one */
export function usePageText(page: MaybeRefOrGetter<number>, pageCount: MaybeRefOrGetter<number>) {
  const { t } = useI18n()
  const { formatNumber } = useNumberFormat()
  return computed(() => {
    const pages = toValue(pageCount)
    return pages === 1 ? null : t('openList.page', { page: formatNumber(toValue(page)), pages: formatNumber(pages) })
  })
}

/**
 * Pages of a list that is completely in the browser, for PaginationBar (usePagedList is for those the server pages).
 * A page in the URL that does not exist shows the last one.
 */
export function useBrowserPages<T>(rows: MaybeRefOrGetter<readonly T[]>, top?: Readonly<Ref<HTMLElement | null>>) {
  const inUrl = useUrlPage(top)
  const pageCount = computed(() => Math.max(1, Math.ceil(toValue(rows).length / PAGE_SIZE)))
  const page = computed({
    get: () => Math.min(inUrl.value, pageCount.value),
    set: (value) => { inUrl.value = value },
  })
  const pageRows = computed(() => toValue(rows).slice((page.value - 1) * PAGE_SIZE, page.value * PAGE_SIZE))
  return { page, pageCount, pageRows, pageText: usePageText(page, pageCount) }
}
