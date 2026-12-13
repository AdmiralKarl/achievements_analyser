import { getCurrentScope, onScopeDispose, ref, type Ref } from 'vue'

export const AUTO_REFRESH_MS = 5_000

const TYPED_INTO = new Set(['INPUT', 'TEXTAREA', 'SELECT'])

/** A dialog is open or a field has the focus: new data now could move what the user is working on */
export function userIsBusy(): boolean {
  if (document.querySelector('.modal.show') !== null) return true
  const active = document.activeElement as HTMLElement | null
  return active !== null && (TYPED_INTO.has(active.tagName) || active.isContentEditable)
}

export interface AutoRefresh {
  /** false: stopped by the user */
  on: Ref<boolean>
  /** Stop, or go on at once */
  toggle: () => void
}

/**
 * Calls `refresh` every few seconds while the page is open. Skipped in a background tab, so a forgotten tab does not
 * ask the server all day, and while the user is busy (userIsBusy).
 */
export function useAutoRefresh(refresh: () => void, intervalMs: number = AUTO_REFRESH_MS): AutoRefresh {
  const on = ref(true)
  const timer = setInterval(() => {
    if (on.value && !document.hidden && !userIsBusy()) refresh()
  }, intervalMs)
  // Outside a component or scope (e.g. in a test) the caller has to stop the scope itself
  if (getCurrentScope() !== undefined) onScopeDispose(() => clearInterval(timer))

  function toggle(): void {
    on.value = !on.value
    if (on.value) refresh()
  }
  return { on, toggle }
}
