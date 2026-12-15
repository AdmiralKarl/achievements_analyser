import type { RouteLocationRaw } from 'vue-router'

import { useChosenGroup } from '@/composables/useChosenGroup'

/** The page of a game, in the view of one player if given, and only with the group the page here is limited to */
export function useGameLink() {
  const { choice } = useChosenGroup()
  return (appId: number, account: number | null = null): RouteLocationRaw => ({
    name: 'game',
    params: { appId },
    query: { ...(account === null ? {} : { account: String(account) }), ...choice.value },
  })
}
