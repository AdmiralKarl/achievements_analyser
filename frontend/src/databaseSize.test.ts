import { expect, test } from 'vitest'

import type { TableSize } from '@/api/types'
import { sizeParts } from '@/databaseSize'

const table = (name: string, total_bytes: number): TableSize => ({ name, total_bytes, estimated_rows: null })
const size = { total_bytes: 100, tables: [table('achievement', 40), table('game', 20), table('role', 3), table('web_user', 2)] }

test('the largest tables, the others and the rest add up to the whole', () => {
  const parts = sizeParts(size, 2)

  expect(parts.largest.map((part) => part.name)).toEqual(['achievement', 'game'])
  expect(parts.others).toEqual({ count: 2, bytes: 5 })
  expect(parts.systemBytes).toBe(35)
})

test('without more tables than shown there are no others', () => {
  expect(sizeParts(size, 8).others).toEqual({ count: 0, bytes: 0 })
})
