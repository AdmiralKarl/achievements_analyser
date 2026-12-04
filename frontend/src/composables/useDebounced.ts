import { onScopeDispose, readonly, shallowRef, watch, type Ref } from 'vue'

/** The value of `source` once it has not changed for `wait` milliseconds, so that not every letter typed asks the server */
export function useDebounced<T>(source: () => T, wait: number): Readonly<Ref<T>> {
  const rested = shallowRef(source())
  let timer: ReturnType<typeof setTimeout> | undefined
  watch(source, (value) => {
    clearTimeout(timer)
    timer = setTimeout(() => { rested.value = value }, wait)
  })
  onScopeDispose(() => { clearTimeout(timer) }, true)
  return readonly(rested) as Readonly<Ref<T>>
}
