/**
 * Layout of the beeswarm in GamePercentageSwarm.vue: where the dots and their labels go. Only numbers, no drawing.
 * The positions follow from the values alone, so every dot keeps its place on every load.
 */

/** A dot of the swarm */
export interface SwarmEntry {
  appId: number
  name: string
  /** 0–100 */
  value: number
}

/** Lowest first; ties by name in the order of the language */
export function sortedByValue<T extends SwarmEntry>(entries: readonly T[], language: string): T[] {
  return [...entries].sort((a, b) => a.value - b.value || a.name.localeCompare(b.name, language))
}

/** Distances below this (px) are rounding errors */
const TOLERANCE = 0.001

/**
 * Vertical offset of every dot from the middle line ("dodge"). Each dot, in the order of its value, takes the offset
 * closest to the middle where it touches no dot placed before. `diameter` is the distance two dots keep.
 *
 * Runs on every frame while zooming. Two things keep it fast although many games can share a value: `sorted` is
 * ascending, so only the dots placed last can be close enough; and each of them forbids a range of offsets, so the
 * closest free one is found by joining these ranges instead of trying every position against every dot.
 */
export function dodge(sorted: readonly SwarmEntry[], x: (value: number) => number, diameter: number): Map<number, number> {
  const offsets = new Map<number, number>()
  let near: { x: number; y: number }[] = []
  for (const { appId, value } of sorted) {
    const cx = x(value)
    near = near.filter((other) => cx - other.x < diameter)
    const forbidden = near.map((other) => {
      const reach = Math.sqrt(diameter ** 2 - (other.x - cx) ** 2)
      return { from: other.y - reach, to: other.y + reach }
    })
    const y = closestFree(forbidden)
    near.push({ x: cx, y })
    offsets.set(appId, y)
  }
  return offsets
}

/** The number closest to 0 inside none of the ranges; their ends are free. At equal distance the positive one. */
function closestFree(ranges: { from: number; to: number }[]): number {
  ranges.sort((a, b) => a.from - b.from)
  // Joins overlapping ranges from the lowest on, until a gap leaves 0 free or the joined range around 0 is complete
  let from = -Infinity
  let to = -Infinity
  for (const range of ranges) {
    if (range.from >= to - TOLERANCE) {
      if (to > TOLERANCE) break
      from = range.from
    }
    to = Math.max(to, range.to)
  }
  if (from >= -TOLERANCE || to <= TOLERANCE) return 0
  return to <= -from + TOLERANCE ? to : from
}

/** The offsets, squeezed if one is further from the middle than `limit` */
export function squeezed(offsets: Map<number, number>, limit: number): Map<number, number> {
  const tallest = Math.max(0, ...[...offsets.values()].map(Math.abs))
  if (tallest <= limit) return offsets
  return new Map([...offsets].map(([appId, y]) => [appId, (y * limit) / tallest]))
}

/** Dots with the same value */
export interface SwarmGroup<T extends SwarmEntry> {
  value: number
  entries: T[]
}

/** One group per value, in the order of `sorted` */
export function groupedByValue<T extends SwarmEntry>(sorted: readonly T[]): SwarmGroup<T>[] {
  const groups: SwarmGroup<T>[] = []
  for (const entry of sorted) {
    const last = groups.at(-1)
    if (last?.value === entry.value) last.entries.push(entry)
    else groups.push({ value: entry.value, entries: [entry] })
  }
  return groups
}

/** The `perEnd` first and last items; with few items all of them, split into a lower and an upper half */
export function bothEnds<T>(items: readonly T[], perEnd: number): { low: T[]; high: T[] } {
  const count = Math.min(perEnd, items.length / 2)
  return { low: items.slice(0, Math.ceil(count)), high: items.slice(items.length - Math.floor(count)) }
}

/**
 * Places labels in rows, from left to right: each is centered at its `x` but kept between `left` and `right`, in the
 * first row where it does not touch the label before it. Adds the center and the row (0 = first) to each label.
 */
export function labelPositions<T extends { x: number; width: number }>(
  labels: readonly T[],
  left: number,
  right: number,
): (T & { center: number; row: number })[] {
  const rowEnds: number[] = []
  return labels.map((label) => {
    const { x, width } = label
    const start = Math.min(Math.max(x - width / 2, left), right - width)
    const free = rowEnds.findIndex((end) => end <= start)
    const row = free === -1 ? rowEnds.length : free
    rowEnds[row] = start + width
    return { ...label, center: start + width / 2, row }
  })
}
