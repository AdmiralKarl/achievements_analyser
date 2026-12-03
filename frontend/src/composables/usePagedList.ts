import { computed, watch, type Ref } from 'vue'

import { useAnswer } from '@/composables/useAnswer'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useQueryParams, type QueryChanges } from '@/composables/useQueryParams'
import { languageOf, useI18n } from '@/i18n'

const PAGE_SIZE = 50

/** What every answer with one page of a list has (CONVENTIONS.md §12) */
interface PagedAnswer {
  total: number
  page: number
  page_size: number
}

/** At least 1, also for an empty list */
export const pageCountOf = (answer: PagedAnswer | null): number => (answer ? Math.max(1, Math.ceil(answer.total / answer.page_size)) : 1)

/**
 * A list the server pages, with the page in the URL (?page=), for PaginationBar. `request` gives the path of the API and
 * the list's own parameters; language and page are added here.
 */
export function usePagedList<T extends PagedAnswer>(
  request: () => { path: string; query: Record<string, string> },
  /** Where to scroll to for another page; without it to the top of the window */
  top?: Readonly<Ref<HTMLElement | null>>,
) {
  const { t, locale } = useI18n()
  const { formatNumber } = useNumberFormat()
  const params = useQueryParams()

  const toParam = (value: number) => (value === 1 ? undefined : String(value))
  const page = computed<number>({
    get: () => params.getPositive('page') ?? 1,
    set: (value) => {
      params.set({ page: toParam(value) })
      if (top === undefined) window.scrollTo({ top: 0 })
      else top.value?.scrollIntoView()
    },
  })

  const url = computed(() => {
    const { path, query } = request()
    const all = { lang: languageOf(locale.value), page: String(page.value), page_size: String(PAGE_SIZE), ...query }
    return `${path}?${new URLSearchParams(all)}`
  })
  const { data: result, loading, error } = useAnswer<T>(url)
  const pageCount = computed(() => pageCountOf(result.value))

  // A link to a page that does not exist (any more): show the last one
  watch(result, (answer) => {
    if (answer && answer.page > pageCount.value) params.set({ page: toParam(pageCount.value) }, { replace: true })
  })

  /** For the line above the list, "page 2 of 7"; null if there is only one */
  const pageText = computed(() =>
    pageCount.value === 1 ? null : t('openList.page', { page: formatNumber(page.value), pages: formatNumber(pageCount.value) }),
  )

  /** Changes settings of the list in the URL; another list begins with its first page */
  function setFilters(changes: QueryChanges): void {
    params.set({ ...changes, page: undefined })
  }

  return { result, loading, error, url, page, pageCount, pageText, setFilters }
}
