import { ref, watch, type Ref } from 'vue'

/**
 * A choice of the user that this browser remembers (localStorage), e.g. how a list is shown.
 * An unknown stored value counts as none: `fallback`.
 */
export function useStoredChoice<T extends string>(storageKey: string, allowed: readonly T[], fallback: T): Ref<T> {
  const stored = localStorage.getItem(storageKey)
  const choice = ref((allowed as readonly string[]).includes(stored ?? '') ? (stored as T) : fallback) as Ref<T>
  watch(choice, (value) => localStorage.setItem(storageKey, value))
  return choice
}
