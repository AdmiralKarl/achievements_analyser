import { expect, test } from 'vitest'

import { bothEnds, dodge, groupedByValue, labelPositions, sortedByValue, squeezed, type SwarmEntry } from '@/swarmLayout'

const entry = (appId: number, value: number, name = `Game ${appId}`): SwarmEntry => ({ appId, name, value })
const entries = (...values: number[]) => values.map((value, index) => entry(index, value))
/** 10 px per percent */
const x = (value: number) => value * 10
const DIAMETER = 10

test('ties are sorted by name in the chosen language', () => {
  const sorted = sortedByValue([entry(1, 5, 'Zelda'), entry(2, 5, 'Öko'), entry(3, 1, 'Zoo')], 'de')
  expect(sorted.map(({ name }) => name)).toEqual(['Zoo', 'Öko', 'Zelda'])
  // Swedish puts ö after z
  expect(sortedByValue(sorted, 'sv').map(({ name }) => name)).toEqual(['Zoo', 'Zelda', 'Öko'])
})

test('dots with enough room stay on the middle line', () => {
  expect([...dodge(entries(1, 2, 3.5), x, DIAMETER).values()]).toEqual([0, 0, 0])
})

test('dots with the same value are stacked to both sides of the middle', () => {
  const offsets = [...dodge(entries(5, 5, 5, 5, 5), x, DIAMETER).values()]
  expect(offsets).toEqual([0, 10, -10, 20, -20])
})

test('a dot moves only as far as it must to touch its neighbor', () => {
  // 6 px beside it, so 8 px above it (6² + 8² = 10²)
  expect(dodge(entries(1, 1.6), x, DIAMETER).get(1)).toBeCloseTo(8)
})

test('a dot goes into a gap between others when it fits', () => {
  // The first three leave the middle free for a dot 10 px to the right, the fourth closes it for the fifth
  const offsets = dodge(entries(1, 1, 1, 2, 2), x, DIAMETER)
  expect(offsets.get(3)).toBe(0)
  expect(offsets.get(4)).toBeCloseTo(10)
})

test('no two dots cover each other', () => {
  const sorted = entries(...Array.from({ length: 300 }, (_, index) => Math.round(((index * 37) % 101) ** 1.5) / 100).sort((a, b) => a - b))
  const offsets = dodge(sorted, x, DIAMETER)
  const dots = sorted.map(({ appId, value }) => ({ x: x(value), y: offsets.get(appId) ?? NaN }))
  const distances = dots.flatMap((dot, index) => dots.slice(0, index).map((other) => Math.hypot(dot.x - other.x, dot.y - other.y)))
  expect(Math.min(...distances)).toBeGreaterThan(DIAMETER - 0.01)
})

test('a swarm that is too tall is squeezed evenly, others stay as they are', () => {
  const offsets = new Map([[1, 0], [2, 40], [3, -20]])
  expect(squeezed(offsets, 10)).toEqual(new Map([[1, 0], [2, 10], [3, -5]]))
  expect(squeezed(offsets, 40)).toBe(offsets)
  expect(squeezed(new Map(), 10).size).toBe(0)
})

test('dots with the same value form a group', () => {
  const groups = groupedByValue(entries(1, 1, 2))
  expect(groups.map(({ value, entries }) => [value, entries.map(({ appId }) => appId)])).toEqual([[1, [0, 1]], [2, [2]]])
})

test('both ends are taken, few items are halved without taking one twice', () => {
  expect(bothEnds([1, 2, 3, 4, 5, 6], 2)).toEqual({ low: [1, 2], high: [5, 6] })
  expect(bothEnds([1, 2, 3], 2)).toEqual({ low: [1, 2], high: [3] })
  expect(bothEnds([1], 2)).toEqual({ low: [1], high: [] })
  expect(bothEnds([], 2)).toEqual({ low: [], high: [] })
})

test('labels that would touch go into the next row, at the edges they are moved inwards', () => {
  const labels = [{ x: 5, width: 40 }, { x: 30, width: 40 }, { x: 70, width: 40 }, { x: 98, width: 40 }]
  expect(labelPositions(labels, 0, 100).map(({ center, row }) => ({ center, row }))).toEqual([
    { center: 20, row: 0 },
    { center: 30, row: 1 },
    { center: 70, row: 0 },
    { center: 80, row: 1 },
  ])
})
