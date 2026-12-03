import { ref, shallowRef, toValue, watch, type MaybeRefOrGetter, type Ref, type ShallowRef } from 'vue'

import { ApiError, getJson } from '@/api/client'
import { errorMessage } from '@/api/errorMessage'

export interface Answer<T> {
  data: ShallowRef<T | null>
  loading: Ref<boolean>
  error: Ref<string | null>
  /** The error is a 404: what was asked for does not exist */
  notFound: Ref<boolean>
}

/**
 * The answer to a GET request whose path changes with settings (filters, page, language): asked at once and again on
 * every change. The previous answer stays until the new one is there (`loading` meanwhile), and an older answer
 * arriving late never replaces a newer one; the same goes for errors. `data` is null until the first answer. While the
 * path is null, nothing is asked for and the last answer stays.
 *
 * A page that shows something else (another game, not just another filter) has to set `data` to null itself.
 */
export function useAnswer<T>(path: MaybeRefOrGetter<string | null>): Answer<T> {
  const data = shallowRef<T | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)
  const notFound = ref(false)

  async function load(asked: string | null): Promise<void> {
    loading.value = asked !== null
    error.value = null
    notFound.value = false
    if (asked === null) return
    try {
      const answer = await getJson<T>(asked)
      if (asked === toValue(path)) data.value = answer
    } catch (caught) {
      if (asked === toValue(path)) {
        error.value = errorMessage(caught)
        notFound.value = caught instanceof ApiError && caught.status === 404
      }
    } finally {
      if (asked === toValue(path)) loading.value = false
    }
  }
  watch(() => toValue(path), load, { immediate: true })

  return { data, loading, error, notFound }
}
