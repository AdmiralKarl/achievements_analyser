import Fuse, { type FuseResult, type IFuseOptions } from 'fuse.js'
import { computed, toValue, type MaybeRefOrGetter } from 'vue'

/** Start and end (both inclusive) of a matched part of a text, as Fuse.js reports it */
export type MatchRange = readonly [number, number]

export interface FuzzyHit<T> {
  item: T
  /** 0 is a perfect match, 1 no match at all */
  score: number
  /** Matched parts per searched key; a key without match is missing */
  matches: Partial<Record<string, readonly MatchRange[]>>
}

/**
 * Settings for every list (PLAN_frontend/PLAN.md, T5), tried out with game names:
 * - threshold 0.4: "protal" still finds Portal, "hollow night" Hollow Knight; 0.3 missed "protal"
 * - ignoreLocation: a word may stand anywhere in a long name ("civ" in "Sid Meier's Civilization VI")
 * - minMatchCharLength 2: no single letters marked all over a name
 */
const OPTIONS: IFuseOptions<unknown> = {
  threshold: 0.4,
  ignoreLocation: true,
  ignoreDiacritics: true,
  minMatchCharLength: 2,
  includeScore: true,
  includeMatches: true,
}

/**
 * Fault-tolerant search in a list that is completely in the browser (CONVENTIONS.md §12), with Fuse.js.
 * Searches the string fields `keys` of each item; null fields are skipped. `hits` is null for an empty query
 * (nothing searched: show the list as it is), else the matching items, best first.
 */
export function useFuzzySearch<T>(items: MaybeRefOrGetter<readonly T[]>, keys: readonly (keyof T & string)[], query: MaybeRefOrGetter<string>) {
  // The index is built once per list, not per keystroke
  const fuse = computed(() => new Fuse<T>(toValue(items), { ...(OPTIONS as IFuseOptions<T>), keys: [...keys] }))

  const hits = computed<FuzzyHit<T>[] | null>(() => {
    const wanted = toValue(query).trim()
    if (!wanted) return null
    return fuse.value.search(wanted).map(toHit)
  })

  /** The hit of an item, to mark its matched parts; undefined if it is no hit or nothing is searched */
  const hitOf = computed(() => new Map((hits.value ?? []).map((hit) => [hit.item, hit])))

  return { hits, hitOf }
}

function toHit<T>(result: FuseResult<T>): FuzzyHit<T> {
  const matches: Partial<Record<string, readonly MatchRange[]>> = {}
  for (const match of result.matches ?? []) {
    if (match.key) matches[match.key] = match.indices
  }
  return { item: result.item, score: result.score ?? 0, matches }
}
