import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { ApiError, freshCsrfToken, getJson, LOGIN_PATH, postJson } from '@/api/client'

/** GET /api/me (web/account.py) */
export interface User {
  username: string
  roles: string[]
}

/** RoleName.ADMIN in database/user_models.py */
const ADMIN_ROLE = 'admin'

/** Who is logged in. The session itself is the server's cookie; this only mirrors it for the interface. */
export const useAuthStore = defineStore('auth', () => {
  const user = ref<User | null>(null)
  const checked = ref(false)
  const loggedIn = computed(() => user.value !== null)
  /** Only decides what the interface shows; the server checks the role itself on every /api/admin request */
  const isAdmin = computed(() => user.value?.roles.includes(ADMIN_ROLE) ?? false)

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
    await load()
  }

  async function logout(): Promise<void> {
    await postJson('/api/auth/logout')
    user.value = null
  }

  /** The session ended on the server (e.g. after 12 hours) */
  function forget(): void {
    user.value = null
  }

  return { user, loggedIn, isAdmin, load, ensureChecked, login, logout, forget }
})
