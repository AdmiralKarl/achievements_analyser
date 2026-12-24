import { computed, ref } from 'vue'

/** As many as there are colors (--app-line-1 to -8 in theme.css) */
export const MOST_LINES = 8
const SHOWN_AT_FIRST = 4

const lineColor = (slot: number | undefined): string => (slot === undefined ? 'var(--bs-border-color)' : `var(--app-line-${slot})`)

/**
 * Which accounts have a line in a chart, and its color. At first the first ones of `accountIds`. A shown line never
 * changes its color, and an account keeps it while its line is hidden, unless one beyond the eighth needed it.
 */
export function useLineChoice(accountIds: readonly number[]) {
  const shown = ref(new Set(accountIds.slice(0, SHOWN_AT_FIRST)))
  const slots = ref(new Map(accountIds.slice(0, MOST_LINES).map((accountId, index) => [accountId, index + 1])))
  const full = computed(() => shown.value.size >= MOST_LINES)

  const isShown = (accountId: number): boolean => shown.value.has(accountId)
  const colorOf = (accountId: number): string => lineColor(slots.value.get(accountId))

  /** Does nothing if it would be one line too many */
  function toggle(accountId: number): void {
    if (shown.value.delete(accountId) || full.value) return
    const taken = new Set([...shown.value].map((other) => slots.value.get(other)))
    const own = slots.value.get(accountId)
    if (own === undefined || taken.has(own)) {
      let free = 1
      while (taken.has(free)) free += 1
      slots.value.set(accountId, free)
    }
    shown.value.add(accountId)
  }

  return { isShown, colorOf, full, toggle }
}
