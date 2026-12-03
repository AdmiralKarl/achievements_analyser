import { beforeEach, expect, test } from 'vitest'

import { useNumberFormat } from '@/composables/useNumberFormat'
import { i18n } from '@/i18n'

beforeEach(() => {
  i18n.global.locale.value = 'en'
})

test.each([
  [0, '0%'],
  [0.001, '1%'],
  [0.414, '41%'],
  [0.999, '99%'],
  [1, '100%'],
])('%d is rounded to %s: nothing and everything only if it is exactly that', (share, expected) => {
  expect(useNumberFormat().formatRoundedShare(share)).toBe(expected)
})
