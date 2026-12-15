import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { effectScope } from 'vue'

import { useAutoRefresh, userIsBusy } from '@/composables/useAutoRefresh'

/** What the composable reads of the page */
const page = { hidden: false, dialogOpen: false, focused: null as { tagName: string; isContentEditable: boolean } | null }

beforeEach(() => {
  vi.useFakeTimers()
  Object.assign(page, { hidden: false, dialogOpen: false, focused: null })
  vi.stubGlobal('document', {
    get hidden() {
      return page.hidden
    },
    get activeElement() {
      return page.focused
    },
    querySelector: (selector: string) => (selector === '.modal.show' && page.dialogOpen ? {} : null),
  })
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

function started(): { refresh: ReturnType<typeof vi.fn>; stop: () => void; toggle: () => void } {
  const refresh = vi.fn()
  const scope = effectScope()
  const auto = scope.run(() => useAutoRefresh(refresh, 5_000))
  if (auto === undefined) throw new Error('the scope did not run')
  return { refresh, stop: () => scope.stop(), toggle: auto.toggle }
}

test('refreshes every interval until the page is left', () => {
  const { refresh, stop } = started()

  vi.advanceTimersByTime(4_999)
  expect(refresh).not.toHaveBeenCalled()
  vi.advanceTimersByTime(10_001)
  expect(refresh).toHaveBeenCalledTimes(3)

  stop()
  vi.advanceTimersByTime(20_000)
  expect(refresh).toHaveBeenCalledTimes(3)
})

test('waits in a background tab and while the user is busy', () => {
  const { refresh } = started()

  page.hidden = true
  vi.advanceTimersByTime(5_000)
  page.hidden = false
  page.dialogOpen = true
  vi.advanceTimersByTime(5_000)
  page.dialogOpen = false
  page.focused = { tagName: 'INPUT', isContentEditable: false }
  vi.advanceTimersByTime(5_000)
  expect(refresh).not.toHaveBeenCalled()

  page.focused = { tagName: 'BUTTON', isContentEditable: false }
  vi.advanceTimersByTime(5_000)
  expect(refresh).toHaveBeenCalledTimes(1)
})

test('stopped by the user it waits, and going on refreshes at once', () => {
  const { refresh, toggle } = started()

  toggle()
  vi.advanceTimersByTime(10_000)
  expect(refresh).not.toHaveBeenCalled()

  toggle()
  expect(refresh).toHaveBeenCalledTimes(1)
})

test.each([
  ['TEXTAREA', false, true],
  ['SELECT', false, true],
  ['DIV', true, true],
  ['A', false, false],
])('a focused %s (editable %s) is busy: %s', (tagName, isContentEditable, busy) => {
  page.focused = { tagName, isContentEditable }

  expect(userIsBusy()).toBe(busy)
})
