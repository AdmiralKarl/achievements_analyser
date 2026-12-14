import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { normalizeUsername } from '@/accountRules'
import { ApiError, deleteJson, freshCsrfToken, getJson, LOGIN_PATH, patchJson, postJson } from '@/api/client'
import type { LinkedAccount, Role } from '@/api/types'

/** GET /api/me (web/views/me_views.py) */
export interface User {
  username: string
  roles: Role[]
  /** Linked player accounts, in the order they were linked; may be empty */
  accounts: LinkedAccount[]
}

const ACCOUNTS_PATH = '/api/me/accounts'
/** Flask-Security's endpoint (web/auth/security.py); change password is /api/auth/change */
const CHANGE_USERNAME_PATH = '/api/auth/change-username'
const CHANGE_PASSWORD_PATH = '/api/auth/change'

const USER_ADMIN_ROLES: readonly Role[] = ['admin', 'user_manager']
const QUEUE_ROLES: readonly Role[] = ['admin', 'queue_manager']

/** Who is logged in. The session itself is the server's cookie; this only mirrors it for the interface. */
export const useAuthStore = defineStore('auth', () => {
  const user = ref<User | null>(null)
  const checked = ref(false)
  const loggedIn = computed(() => user.value !== null)
  /** Only decides what the interface shows; the server checks the role itself on every /api/admin request */
  const managesUsers = computed(() => user.value?.roles.some((role) => USER_ADMIN_ROLES.includes(role)) ?? false)
  const managesQueue = computed(() => user.value?.roles.some((role) => QUEUE_ROLES.includes(role)) ?? false)
  const linkedAccounts = computed(() => user.value?.accounts ?? [])
  /** null without linked accounts, and after the main account was unlinked (no other one is promoted) */
  const mainAccount = computed(() => linkedAccounts.value.find((account) => account.is_main) ?? null)

  /** Ask the server whether the session is still valid. */
  async function load(): Promise<void> {
    try {
      user.value = await getJson<User>('/api/me', { expectUnauthorized: true })
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 401)) {
        throw error
      }
      user.value = null
    }
    checked.value = true
  }

  /** Once per page load, before the router shows the first page */
  async function ensureChecked(): Promise<void> {
    if (!checked.value) {
      await load()
    }
  }

  /** Throws ApiError if the server refuses; the reason is deliberately never told (wrong password, locked, ...). */
  async function login(username: string, password: string): Promise<void> {
    await postJson(LOGIN_PATH, { username, password }, await freshCsrfToken())
    // Logged in from here on, even if /api/me fails now: the router asks again before the next page
    try {
      await load()
    } catch {
      checked.value = false
    }
  }

  /** Throws if the server cannot be reached or fails; then the session is still valid. */
  async function logout(): Promise<void> {
    try {
      await postJson('/api/auth/logout')
    } catch (error) {
      // The session had ended already (expired, or logged out on another device)
      if (!(error instanceof ApiError && error.status === 401)) {
        throw error
      }
    }
    user.value = null
  }

  /** The session ended on the server (e.g. after 12 hours) */
  function forget(): void {
    user.value = null
  }

  // Each write answers with all linked accounts afterwards
  function setAccounts(accounts: LinkedAccount[]): void {
    if (user.value) user.value.accounts = accounts
  }

  async function linkAccount(accountId: number): Promise<void> {
    setAccounts(await postJson<LinkedAccount[]>(ACCOUNTS_PATH, { account_id: accountId }))
  }

  async function unlinkAccount(accountId: number): Promise<void> {
    setAccounts(await deleteJson<LinkedAccount[]>(`${ACCOUNTS_PATH}/${accountId}`))
  }

  /** true: this one becomes the main account instead of the old one */
  async function setMainAccount(accountId: number, isMain = true): Promise<void> {
    setAccounts(await patchJson<LinkedAccount[]>(`${ACCOUNTS_PATH}/${accountId}`, { is_main: isMain }))
  }

  /** Throws ApiError with fieldErrors.username if the server refuses (e.g. the name is taken). */
  async function changeUsername(username: string): Promise<void> {
    await postJson(CHANGE_USERNAME_PATH, { username })
    // Changed from here on, even if /api/me fails now: then the name as the server stores it, the rest stays
    if (user.value) user.value.username = normalizeUsername(username)
    try {
      await load()
    } catch {
      // The next page load asks again
    }
  }

  /**
   * Throws ApiError with fieldErrors (password: wrong current password, new_password, new_password_confirm).
   * The server logs the user in again, so the session stays; other sessions of the user end.
   */
  async function changePassword(password: string, newPassword: string, newPasswordConfirm: string): Promise<void> {
    await postJson(CHANGE_PASSWORD_PATH, { password, new_password: newPassword, new_password_confirm: newPasswordConfirm })
  }

  return {
    user,
    loggedIn,
    managesUsers,
    managesQueue,
    linkedAccounts,
    mainAccount,
    load,
    ensureChecked,
    login,
    logout,
    forget,
    linkAccount,
    unlinkAccount,
    setMainAccount,
    changeUsername,
    changePassword,
  }
})
