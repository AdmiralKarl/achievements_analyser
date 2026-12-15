import { computed, watch, type Ref } from 'vue'

import { useAnswer } from '@/composables/useAnswer'
import { useQueryParams, type QueryChanges } from '@/composables/useQueryParams'
import { PAGE_SIZE, pageParam, usePageText, useUrlPage } from '@/composables/useUrlPage'
import { languageOf, useI18n } from '@/i18n'

/** What every answer with one page of a list has (docs/conventions.md §12) */
interface PagedAnswer {
  total: number
  page: number
  page_size: number
}

/** At least 1, also for an empty list */
export const pageCountOf = (answer: PagedAnswer | null): number => (answer ? Math.max(1, Math.ceil(answer.total / answer.page_size)) : 1)

/**
 * A list the server pages, with the page in the URL (?page=), for PaginationBar. `request` gives the path of the API and
 * the list's own parameters; language and page are added here. While it gives null, nothing is asked for and the last
 * answer stays.
 */
export function usePagedList<T extends PagedAnswer>(
  request: () => { path: string; query: Record<string, string> } | null,
  /** Where to scroll to for another page; without it to the top of the window */
  top?: Readonly<Ref<HTMLElement | null>>,
) {
  const { locale } = useI18n()
  const params = useQueryParams()

  const page = useUrlPage(top)

  const url = computed(() => {
    const asked = request()
    if (asked === null) return null
    const { path, query } = asked
    const all = { lang: languageOf(locale.value), page: String(page.value), page_size: String(PAGE_SIZE), ...query }
    return `${path}?${new URLSearchParams(all)}`
  })
  const { data: result, loading, error } = useAnswer<T>(url)
  const pageCount = computed(() => pageCountOf(result.value))

  // A link to a page that does not exist (any more): show the last one
  watch(result, (answer) => {
    if (answer && answer.page > pageCount.value) params.set({ page: pageParam(pageCount.value) }, { replace: true })
  })

  const pageText = usePageText(page, pageCount)

  /** Changes settings of the list in the URL; another list begins with its first page */
  function setFilters(changes: QueryChanges): void {
    params.set({ ...changes, page: undefined })
  }

  return { result, loading, error, url, page, pageCount, pageText, setFilters }
}
