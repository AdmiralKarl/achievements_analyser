import { useRoute, useRouter } from 'vue-router'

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

  return { get, set, getPositive }
}
