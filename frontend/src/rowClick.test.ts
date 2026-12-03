import { afterEach, expect, test, vi } from 'vitest'

import { isRowClick } from '@/rowClick'

/** Without a browser: a click on something inside (or outside) a link or button, with or without selected text */
function click({ inButton, selection }: { inButton: boolean; selection: 'None' | 'Caret' | 'Range' }): MouseEvent {
  vi.stubGlobal('document', { getSelection: () => ({ type: selection }) })
  return { target: { closest: (selector: string) => (inButton && selector === 'a, button' ? {} : null) } } as unknown as MouseEvent
}

afterEach(() => {
  vi.unstubAllGlobals()
})

test.each([
  ['on the row', { inButton: false, selection: 'None' }, true],
  ['on the row, where the last click left the cursor', { inButton: false, selection: 'Caret' }, true],
  ['on a link or button in it', { inButton: true, selection: 'None' }, false],
  ['at the end of selecting text', { inButton: false, selection: 'Range' }, false],
] as const)('a click %s', (_, where, expected) => {
  expect(isRowClick(click(where))).toBe(expected)
})
