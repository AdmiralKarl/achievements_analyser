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

test.each([
  [0, '0 kB'],
  [512, '0.5 kB'],
  [8192, '8 kB'],
  [1024 ** 2 - 1, '1 MB'],
  [13_002_342, '12.4 MB'],
  [1024 ** 3, '1 GB'],
  [1500 * 1024 ** 3, '1,500 GB'],
])('%d bytes are shown as %s', (bytes, expected) => {
  expect(useNumberFormat().formatBytes(bytes)).toBe(expected)
})

test.each([
  [1.24, '+1.2'],
  [-1.25, '-1.3'],
  [0.04, '0.0'],
  [-0.04, '0.0'],
])('a change of %d points is shown as %s', (points, expected) => {
  expect(useNumberFormat().formatDifference(points)).toBe(expected)
})

test('sizes follow the chosen language', () => {
  i18n.global.locale.value = 'de'
  expect(useNumberFormat().formatBytes(13_002_342).replace(/\s/, ' ')).toBe('12,4 MB')
})
