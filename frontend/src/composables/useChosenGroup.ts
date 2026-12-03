import { computed, inject, provide, ref, watch, type ComputedRef, type InjectionKey, type Ref } from 'vue'

import type { Group } from '@/api/types'
import { useAnswer } from '@/composables/useAnswer'
import { useQueryParams } from '@/composables/useQueryParams'
import { groupApiPath, type GroupChoice } from '@/groupChoice'

/**
 * The group or comparison a page over all players is limited to, in the URL as ?group=3 or ?members=7,8 (T12). The page
 * provides it; its parts use it for their requests and to keep the group in their links to a game.
 */
export interface ChosenGroup {
  /** null: all players */
  choice: ComputedRef<GroupChoice | null>
  /** null while loading, after an error and without a choice */
  group: Readonly<Ref<Group | null>>
  error: Readonly<Ref<string | null>>
  /** Whether a player is in it; without a choice everyone is, while loading nobody */
  includes: (accountId: number) => boolean
  /**
   * Another group, or null for all players; its list starts at the first page. A player the page is filtered by stays
   * if they are among `members`.
   */
  choose: (next: GroupChoice | null, members?: readonly { account_id: number }[]) => void
}

const ALL_PLAYERS: ChosenGroup = {
  choice: computed(() => null),
  group: ref(null),
  error: ref(null),
  includes: () => true,
  choose: () => undefined,
}

const KEY: InjectionKey<ChosenGroup> = Symbol('chosenGroup')

export function loadChosenGroup(): ChosenGroup {
  const params = useQueryParams()
  const choice = computed<GroupChoice | null>(() => {
    const group = params.get('group')
    if (group !== undefined) return { group }
    const members = params.get('members')
    return members === undefined ? null : { members }
  })
  const path = computed(() => (choice.value === null ? null : groupApiPath(choice.value)))
  const { data: group, error } = useAnswer<Group>(path)
  watch(path, () => (group.value = null))

  const memberIds = computed(() => new Set(group.value?.members.map((member) => member.account_id)))

  function choose(next: GroupChoice | null, members: readonly { account_id: number }[] = []): void {
    const player = params.getPositive('player')
    const keepsPlayer = next === null || members.some((member) => member.account_id === player)
    params.set({ group: undefined, members: undefined, ...next, page: undefined, ...(keepsPlayer ? {} : { player: undefined }) })
  }

  return { choice, group, error, includes: (accountId) => choice.value === null || memberIds.value.has(accountId), choose }
}

export function provideChosenGroup(): ChosenGroup {
  const chosen = loadChosenGroup()
  provide(KEY, chosen)
  return chosen
}

/** On a page that knows no groups: all players */
export const useChosenGroup = (): ChosenGroup => inject(KEY, ALL_PLAYERS)
