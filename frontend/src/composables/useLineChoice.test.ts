import { expect, test } from 'vitest'

import { MOST_LINES, useLineChoice } from '@/composables/useLineChoice'

const accounts = (count: number) => Array.from({ length: count }, (_, index) => index + 1)

test('at first the first four are shown, all in colors of their own', () => {
  const lines = useLineChoice([7, 3, 9, 1, 5])

  expect([7, 3, 9, 1, 5].map(lines.isShown)).toEqual([true, true, true, true, false])
  expect([7, 3, 5].map(lines.colorOf)).toEqual(['var(--app-line-1)', 'var(--app-line-2)', 'var(--app-line-5)'])
})

test('an account keeps its color when it is hidden and shown again', () => {
  const lines = useLineChoice(accounts(8))
  lines.toggle(1)
  lines.toggle(5)
  lines.toggle(1)

  expect([1, 5].map(lines.colorOf)).toEqual(['var(--app-line-1)', 'var(--app-line-5)'])
})

test('no more lines than colors', () => {
  const lines = useLineChoice(accounts(10))
  for (const accountId of [5, 6, 7, 8]) lines.toggle(accountId)
  expect(lines.full.value).toBe(true)

  lines.toggle(9)
  expect(lines.isShown(9)).toBe(false)
  lines.toggle(8)
  expect([lines.isShown(8), lines.full.value]).toEqual([false, false])
})

test('one beyond the eighth takes a color no shown line has', () => {
  const lines = useLineChoice(accounts(10))
  for (const accountId of [5, 6, 7, 8]) lines.toggle(accountId)
  lines.toggle(3)
  lines.toggle(9)
  expect(lines.colorOf(9)).toBe('var(--app-line-3)')

  // Its color is taken now, that of another hidden one is free
  lines.toggle(6)
  lines.toggle(3)
  expect([3, 9].map(lines.colorOf)).toEqual(['var(--app-line-6)', 'var(--app-line-3)'])
  const shown = accounts(10).filter(lines.isShown)
  expect(new Set(shown.map(lines.colorOf)).size).toBe(MOST_LINES)
})
