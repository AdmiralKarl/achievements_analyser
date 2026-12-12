import { getCurrentScope, onScopeDispose, ref, shallowRef, toValue, watch, type MaybeRefOrGetter, type Ref, type ShallowRef } from 'vue'

import { ApiError, getJson } from '@/api/client'
import { errorMessage } from '@/api/errorMessage'

export interface Answer<T> {
  data: ShallowRef<T | null>
  loading: Ref<boolean>
  error: Ref<string | null>
  /** The error is a 404: what was asked for does not exist */
  notFound: Ref<boolean>
  /** Asks for the same path again, after something on the server changed */
  reload: () => void
}

/**
 * The answer to a GET request whose path changes with settings (filters, page, language): asked at once and again on
 * every change. The previous answer stays until the new one is there (`loading` meanwhile), and an older answer
 * arriving late never replaces a newer one; the same goes for errors. A request that is no longer wanted (new path,
 * reload, the page is left) is aborted, so the server stops working on it. `data` is null until the first answer.
 * While the path is null, nothing is asked for and the last answer stays.
 *
 * A page that shows something else (another game, not just another filter) has to set `data` to null itself.
 */
export function useAnswer<T>(path: MaybeRefOrGetter<string | null>): Answer<T> {
  const data = shallowRef<T | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)
  const notFound = ref(false)

  let requests = 0
  let running: AbortController | null = null

  function abort(): void {
    running?.abort()
    running = null
  }

  async function load(asked: string | null): Promise<void> {
    abort()
    const request = ++requests
    /** Nothing newer was asked for, nor is about to be: the watcher only runs a moment after the path changed */
    const isCurrent = () => request === requests && asked === toValue(path)
    loading.value = asked !== null
    error.value = null
    notFound.value = false
    if (asked === null) return
    const controller = new AbortController()
    running = controller
    try {
      const answer = await getJson<T>(asked, { signal: controller.signal })
      if (isCurrent()) data.value = answer
    } catch (caught) {
      // Aborted on purpose: whoever aborted it wants nothing from it, not even the error
      if (isCurrent() && !controller.signal.aborted) {
        error.value = errorMessage(caught)
        notFound.value = caught instanceof ApiError && caught.status === 404
      }
    } finally {
      if (isCurrent()) loading.value = false
    }
  }
  watch(() => toValue(path), load, { immediate: true })
  // Outside a component or scope (e.g. in a test) nothing is left to abort it
  if (getCurrentScope() !== undefined) onScopeDispose(abort)

  return { data, loading, error, notFound, reload: () => void load(toValue(path)) }
}
