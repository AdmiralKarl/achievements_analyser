import { useRoute, useRouter, type LocationQueryRaw, type Router } from 'vue-router'

/** The allowed values of a setting in the URL and the one that counts without it */
export interface QueryChoice<T extends string> {
  choices: readonly T[]
  fallback: T
}

/** undefined removes a value */
export type QueryChanges = Record<string, string | undefined>

/** The query the router is still on its way to (navigating takes a moment), and whether that makes a history entry */
const underway = new WeakMap<Router, { query: LocationQueryRaw; push: boolean }>()

/**
 * Settings of a list kept in the URL's query (T6), so a link or the back button shows the same list. Pages read
 * single values with `get` and parse them themselves (an invalid value counts as missing); `set` changes several at
 * once in one history entry. A value equal to its default is left out (undefined), so the URLs stay short.
 */
export function useQueryParams() {
  const route = useRoute()
  const router = useRouter()

  function get(name: string): string | undefined {
    const value = route.query[name]
    return typeof value === 'string' ? value : undefined
  }

  /**
   * Calls right after one another add up, also from different components. `replace` changes the current history entry,
   * for corrections: with a new entry, "back" would lead to the wrong address and from there right here again.
   */
  function set(changes: QueryChanges, { replace = false } = {}): void {
    const before = underway.get(router)
    // This navigation takes the place of the one underway, so it also has to make that one's history entry
    const next = { query: { ...(before?.query ?? route.query), ...changes }, push: !replace || (before?.push ?? false) }
    underway.set(router, next)
    // The router leaves out whatever is undefined
    const navigation = next.push ? router.push({ query: next.query }) : router.replace({ query: next.query })
    void navigation.finally(() => {
      if (underway.get(router) === next) underway.delete(router)
    })
  }

  /** A whole number ≥ 1, else undefined */
  function getPositive(name: string): number | undefined {
    const value = get(name)
    return value !== undefined && /^[1-9]\d{0,9}$/.test(value) ? Number(value) : undefined
  }

  /** One of `choices`, else `fallback` */
  function getChoice<T extends string>(name: string, { choices, fallback }: QueryChoice<T>): T {
    const value = get(name)
    return choices.find((choice) => choice === value) ?? fallback
  }

  return { get, set, getPositive, getChoice }
}
