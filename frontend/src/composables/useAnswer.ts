import { ref, shallowRef, toValue, watch, type MaybeRefOrGetter, type Ref, type ShallowRef } from 'vue'

import { getJson } from '@/api/client'
import { errorMessage } from '@/api/errorMessage'

/**
 * The answer to a GET request whose path changes with settings (filters, page, language): asked at once and again on
 * every change. The previous answer stays until the new one is there (`loading` meanwhile), and an older answer
 * arriving late never replaces a newer one. `data` is null until the first answer. While the path is null, nothing is
 * asked for and the last answer stays.
 */
export function useAnswer<T>(path: MaybeRefOrGetter<string | null>): { data: ShallowRef<T | null>; loading: Ref<boolean>; error: Ref<string | null> } {
  const data = shallowRef<T | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)

  async function load(asked: string | null): Promise<void> {
    if (asked === null) {
      loading.value = false
      return
    }
    loading.value = true
    error.value = null
    try {
      const answer = await getJson<T>(asked)
      if (asked === toValue(path)) data.value = answer
    } catch (caught) {
      if (asked === toValue(path)) error.value = errorMessage(caught)
    } finally {
      if (asked === toValue(path)) loading.value = false
    }
  }
  watch(() => toValue(path), load, { immediate: true })

  return { data, loading, error }
}
