import { computed, ref, type ComputedRef, type Ref } from 'vue'
import { useI18n } from 'vue-i18n'

/** 1 ascending, -1 descending */
export type SortDirection = 1 | -1

/** null: unknown or not applicable; such rows always go to the end, whatever the direction */
export type SortValue = string | number | null

export interface SortingOptions<K extends string> {
  /** The keys that may be sorted by; anything else (e.g. from the URL) is ignored */
  keys: readonly K[]
  initialKey: K
  initialDirection: SortDirection
  /** The direction a newly chosen key starts with; by default descending (largest or most recent first) */
  firstDirection?: (key: K) => SortDirection
}

export interface Sorting<K extends string> {
  key: Ref<K>
  direction: Ref<SortDirection>
  /** A click on a column head: the same key turns the direction round, another one starts with its first direction */
  sortBy: (key: K) => void
  toggleDirection: () => void
  ariaSort: (key: K) => 'ascending' | 'descending' | 'none'
  /** The state as one value for the server or the URL, as CONVENTIONS.md §12 names it: `name` or `-name` */
  param: ComputedRef<string>
  /** Takes a value made by `param`; false (and nothing changed) for an unknown key */
  setParam: (value: string) => boolean
  /** Compares strings the way the comparator does, e.g. names for a tie-break */
  collator: ComputedRef<Intl.Collator>
  /**
   * A comparison for Array.sort in the browser. Strings compare in the chosen language, ignoring case and accents,
   * with numbers inside them in numeric order. Equal values go by `tieBreak`, so the order does not jump.
   */
  comparator: <T>(value: (item: T, key: K) => SortValue, tieBreak?: (a: T, b: T) => number) => (a: T, b: T) => number
}

/**
 * Which column a list is sorted by and in which direction, for a table sorted in the browser (CONVENTIONS.md §12)
 * as well as for a list the server sorts (`param`). The column heads are SortableHeader.
 */
export function useSorting<K extends string>(options: SortingOptions<K>): Sorting<K> {
  const { locale } = useI18n()
  const key = ref(options.initialKey) as Ref<K>
  const direction = ref<SortDirection>(options.initialDirection)
  const firstDirection = options.firstDirection ?? (() => -1)

  function sortBy(next: K): void {
    if (next === key.value) {
      toggleDirection()
    } else {
      key.value = next
      direction.value = firstDirection(next)
    }
  }

  function toggleDirection(): void {
    direction.value = direction.value === 1 ? -1 : 1
  }

  function ariaSort(column: K): 'ascending' | 'descending' | 'none' {
    if (column !== key.value) return 'none'
    return direction.value === 1 ? 'ascending' : 'descending'
  }

  const param = computed(() => (direction.value === 1 ? key.value : `-${key.value}`))

  function setParam(value: string): boolean {
    const descending = value.startsWith('-')
    const wanted = descending ? value.slice(1) : value
    if (!(options.keys as readonly string[]).includes(wanted)) return false
    key.value = wanted as K
    direction.value = descending ? -1 : 1
    return true
  }

  const collator = computed(() => new Intl.Collator(locale.value, { sensitivity: 'base', numeric: true }))

  function comparator<T>(value: (item: T, key: K) => SortValue, tieBreak: (a: T, b: T) => number = () => 0) {
    return (a: T, b: T): number => {
      const x = value(a, key.value)
      const y = value(b, key.value)
      if (x === null || y === null) {
        if (x !== y) return x === null ? 1 : -1
        return tieBreak(a, b)
      }
      const order = typeof x === 'string' && typeof y === 'string' ? collator.value.compare(x, y) : Number(x) - Number(y)
      return order * direction.value || tieBreak(a, b)
    }
  }

  return { key, direction, sortBy, toggleDirection, ariaSort, param, setParam, collator, comparator }
}

