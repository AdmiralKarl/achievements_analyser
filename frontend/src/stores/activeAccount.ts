import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import type { LinkedAccount } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

/**
 * Whose point of view the pages with a "me" part show (PLAN_frontend/PLAN.md, T4): one of the linked accounts,
 * chosen with AccountPicker on those pages. The choice is remembered in this browser (localStorage), like language
 * and color mode; it belongs to the cookie question in TODO.md (Betrieb).
 *
 * Falls back to the main account when nothing was chosen or the chosen one is no longer linked, and to the first
 * linked account if there is no main account. null without linked accounts: the pages show LinkAccountHint.
 */
const STORAGE_KEY = 'active-account'

function storedId(): number | null {
  const value = Number(localStorage.getItem(STORAGE_KEY))
  return Number.isInteger(value) && value > 0 ? value : null
}

export const useActiveAccountStore = defineStore('activeAccount', () => {
  const auth = useAuthStore()
  const chosenId = ref<number | null>(storedId())

  const account = computed<LinkedAccount | null>(() => {
    const linked = auth.linkedAccounts
    return linked.find((entry) => entry.account_id === chosenId.value) ?? auth.mainAccount ?? linked[0] ?? null
  })

  /** Only linked accounts can be chosen; anything else is ignored */
  function choose(accountId: number): void {
    if (!auth.linkedAccounts.some((entry) => entry.account_id === accountId)) return
    chosenId.value = accountId
    localStorage.setItem(STORAGE_KEY, String(accountId))
  }

  return { account, choose }
})
