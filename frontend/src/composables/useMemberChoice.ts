import { computed, ref, shallowRef, toValue, type MaybeRefOrGetter } from 'vue'

import { showsAchievements } from '@/accountVisibility'
import type { AccountInfo } from '@/api/types'

/** As in GroupService (services/group_service.py), which checks them again */
export const MIN_MEMBERS = 2
export const MAX_MEMBERS = 10

/**
 * Choosing the players of a group or comparison (GroupDialog), in the order they were chosen. Who shows no achievements
 * cannot be added, but may stay in a group: the player counts again as soon as the achievements are visible.
 */
export function useMemberChoice(accounts: MaybeRefOrGetter<readonly AccountInfo[]>) {
  const ids = ref<number[]>([])
  const mayStay = shallowRef<ReadonlySet<number>>(new Set())

  const canChoose = (account: AccountInfo) => showsAchievements(account) || mayStay.value.has(account.account_id)

  /** Empty until the accounts are there */
  const chosen = computed(() => {
    const byId = new Map(toValue(accounts).map((account) => [account.account_id, account]))
    return ids.value.map((id) => byId.get(id)).filter((account) => account !== undefined).filter(canChoose)
  })
  const chosenIds = computed(() => new Set(chosen.value.map((account) => account.account_id)))
  const full = computed(() => chosen.value.length >= MAX_MEMBERS)
  const enough = computed(() => chosen.value.length >= MIN_MEMBERS)

  const isChosen = (account: AccountInfo) => chosenIds.value.has(account.account_id)
  /** Whether a click on the account changes anything */
  const canToggle = (account: AccountInfo) => isChosen(account) || (canChoose(account) && !full.value)

  /** Begin with these players; `keepHidden`: also with those who show no achievements */
  function start(accountIds: readonly number[], keepHidden: boolean): void {
    ids.value = [...accountIds]
    mayStay.value = new Set(keepHidden ? accountIds : [])
  }

  function toggle(account: AccountInfo): void {
    if (!canToggle(account)) return
    const id = account.account_id
    ids.value = isChosen(account) ? ids.value.filter((other) => other !== id) : [...ids.value, id]
  }

  return { chosen, full, enough, isChosen, canToggle, start, toggle }
}
