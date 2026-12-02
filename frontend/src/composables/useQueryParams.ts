import { useRoute, useRouter } from 'vue-router'

/** The allowed values of a setting in the URL and the one that counts without it */
export interface QueryChoice<T extends string> {
  choices: readonly T[]
  fallback: T
}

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

  function set(changes: Record<string, string | undefined>): void {
    const query = { ...route.query }
    for (const [name, value] of Object.entries(changes)) {
      if (value === undefined) delete query[name]
      else query[name] = value
    }
    void router.push({ query })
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
